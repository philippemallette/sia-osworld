#!/usr/bin/env python3
"""SIA target agent: run the Pointer harness on an OSWorld subset and report its score.

This is the FIXED runner for the OSWorld harness-improvement task. SIA's meta/feedback
agents improve the *harness* — the files under ``pointer_overrides/`` — NOT this file.

Each generation SIA runs:

    python target_agent.py --dataset_dir <abs dataset dir> --working_dir <gen dir>

and this script:

  1. Overlays this generation's ``pointer_overrides/*`` onto the Pointer agent package in
     the OSWorld clone (originals are backed up and restored afterwards), so the harness
     edits the feedback agent made take effect.
  2. Runs the Pointer multi-env runner over a fixed subset of OSWorld tasks.
  3. Parses each task's ``result.txt`` score and distils each ``traj.jsonl`` into a
     compact, image-free trajectory the feedback agent can read.
  4. Writes ``osworld_scores.json`` plus per-task ``agent_execution/execution_q*.json``.

``evaluate.py`` then aggregates ``osworld_scores.json`` into ``results.json``.

All runtime wiring comes from environment variables (see ``.env.example``); nothing about
*which* models/VMs to use is hard-coded here, so the harness files stay the only thing
worth tuning.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OVERRIDES_DIR = HERE / "pointer_overrides"
POINTER_PKG_SUBDIR = os.path.join("mm_agents", "pointer")

# Trajectory distillation limits (keep the feedback context useful but bounded).
RESPONSE_CHAR_CAP = 1500
MAX_STEPS_KEPT = 80


def _log(msg: str) -> None:
    print(msg, flush=True)


def _env(name: str, default: str | None = None) -> str | None:
    val = os.environ.get(name)
    return val if val not in (None, "") else default


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset_dir", required=True, help="Read-only dataset dir (holds subset.json).")
    p.add_argument("--working_dir", required=True, help="Read-write generation dir for outputs.")
    return p.parse_args()


def load_subset(dataset_dir: Path) -> tuple[Path, dict]:
    subset_path = Path(_env("OSWORLD_SUBSET", str(dataset_dir / "subset.json")))
    if not subset_path.is_file():
        raise SystemExit(f"OSWorld subset meta json not found: {subset_path}")
    with open(subset_path, encoding="utf-8") as f:
        meta = json.load(f)
    n = sum(len(v) for v in meta.values())
    _log(f"  → subset: {subset_path} ({n} task(s) across {len(meta)} domain(s))")
    return subset_path, meta


def apply_overrides(repo_dir: Path) -> list[tuple[Path, Path | None]]:
    """Overlay ``pointer_overrides/*`` onto ``<repo>/mm_agents/pointer/``.

    Returns a list of ``(dst, backup)`` pairs so :func:`restore_overrides` can put the
    clone back exactly as it was.

    Safety: every override file is syntax-checked first. If ANY fails to parse (a bad
    improver edit), we overlay NOTHING and run the clone's baseline harness instead of
    crashing every task — a broken generation degrades to baseline rather than 0/0.
    """
    if not OVERRIDES_DIR.is_dir():
        _log("  ⚠ no pointer_overrides/ dir found; running the unmodified harness")
        return []
    target_dir = repo_dir / POINTER_PKG_SUBDIR
    if not target_dir.is_dir():
        raise SystemExit(f"Pointer package not found at {target_dir}; is OSWORLD_REPO_DIR correct?")

    override_files = [
        src
        for src in sorted(OVERRIDES_DIR.iterdir())
        if src.is_file() and not src.name.startswith("__") and src.suffix == ".py"
    ]

    # Pre-flight: all overrides must be valid Python, or we use baseline.
    import ast

    for src in override_files:
        try:
            ast.parse(src.read_text(encoding="utf-8"))
        except (SyntaxError, OSError) as e:
            _log(f"  ✗ override {src.name} is invalid ({e}); SKIPPING ALL overrides, running baseline harness")
            return []

    backups: list[tuple[Path, Path | None]] = []
    for src in override_files:
        dst = target_dir / src.name
        backup = dst.with_name(dst.name + ".sia_bak") if dst.exists() else None
        if backup is not None:
            shutil.copy2(dst, backup)
        shutil.copy2(src, dst)
        backups.append((dst, backup))
        _log(f"  → overlaid harness file: {src.name}")
    return backups


def restore_overrides(backups: list[tuple[Path, Path | None]]) -> None:
    for dst, backup in backups:
        try:
            if backup is not None and backup.exists():
                shutil.copy2(backup, dst)
                backup.unlink()
        except OSError as e:  # pragma: no cover - best-effort cleanup
            _log(f"  ⚠ failed to restore {dst}: {e}")


def _result_label(working_dir: Path) -> str:
    """A filesystem-safe, generation-unique label (e.g. ``run_1-gen_1``)."""
    raw = f"{working_dir.parent.name}-{working_dir.name}"
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in raw)


def build_runner_cmd(python_exe: str, repo_dir: Path, subset_path: Path, result_dir_rel: str) -> list[str]:
    runner = _env("OSWORLD_RUNNER", "scripts/python/run_multienv_pointer.py")
    cmd = [
        python_exe,
        str(repo_dir / runner),
        "--provider_name", _env("OSWORLD_PROVIDER", "aws"),
        "--headless",
        "--observation_type", _env("OSWORLD_OBS_TYPE", "screenshot"),
        "--action_space", _env("OSWORLD_ACTION_SPACE", "pyautogui"),
        "--model", _env("OSWORLD_MODEL_LABEL", "claude-opus-4-7"),
        "--max_steps", _env("OSWORLD_MAX_STEPS", "30"),
        "--num_envs", _env("OSWORLD_NUM_ENVS", "1"),
        "--test_all_meta_path", str(subset_path),
        "--test_config_base_dir", str(repo_dir / "evaluation_examples"),
        "--result_dir", result_dir_rel,
        "--region", _env("OSWORLD_REGION", "us-east-1"),
    ]
    extra = _env("OSWORLD_EXTRA_ARGS")
    if extra:
        cmd.extend(shlex.split(extra))
    return cmd


def run_pointer(repo_dir: Path, python_exe: str, subset_path: Path, label: str) -> Path:
    """Run the OSWorld/Pointer runner with cwd=repo_dir; return the abs results dir."""
    (repo_dir / "logs").mkdir(exist_ok=True)
    (repo_dir / "results").mkdir(exist_ok=True)
    result_dir_rel = f"./results/sia-{label}"
    abs_result_dir = repo_dir / "results" / f"sia-{label}"
    cmd = build_runner_cmd(python_exe, repo_dir, subset_path, result_dir_rel)
    _log("  → launching OSWorld/Pointer runner:")
    _log("    " + " ".join(shlex.quote(c) for c in cmd))
    # Inherit stdout/stderr so the runner streams live into SIA's captured log.
    completed = subprocess.run(cmd, cwd=str(repo_dir), env=os.environ.copy(), check=False)
    _log(f"  → runner exited with code {completed.returncode}")
    return abs_result_dir


def _task_instruction(repo_dir: Path, domain: str, task_id: str) -> str:
    cfg = repo_dir / "evaluation_examples" / "examples" / domain / f"{task_id}.json"
    try:
        with open(cfg, encoding="utf-8") as f:
            return json.load(f).get("instruction", "")
    except (OSError, json.JSONDecodeError):
        return ""


def _read_score(result_txt: Path) -> float:
    try:
        return float(result_txt.read_text(encoding="utf-8").strip().splitlines()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


def _distill_traj(example_dir: Path) -> list[dict]:
    """Turn a ``traj.jsonl`` into compact, image-free step records."""
    traj_path = example_dir / "traj.jsonl"
    steps: list[dict] = []
    if not traj_path.is_file():
        return steps
    with open(traj_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "Error" in rec and len(rec) == 1:
                steps.append({"error": str(rec["Error"])[:RESPONSE_CHAR_CAP]})
                continue
            resp = rec.get("response")
            steps.append(
                {
                    "step": rec.get("step_num"),
                    "action": rec.get("action"),
                    "response": (str(resp)[:RESPONSE_CHAR_CAP] if resp is not None else None),
                    "reward": rec.get("reward"),
                    "done": rec.get("done"),
                }
            )
            if len(steps) >= MAX_STEPS_KEPT:
                steps.append({"note": "trajectory truncated for length"})
                break
    return steps


def collect_results(repo_dir: Path, abs_result_dir: Path) -> list[dict]:
    """Find every ``result.txt`` under the results dir and distil each task."""
    tasks: list[dict] = []
    for result_txt in sorted(glob.glob(str(abs_result_dir / "**" / "result.txt"), recursive=True)):
        example_dir = Path(result_txt).parent
        task_id = example_dir.name
        domain = example_dir.parent.name
        score = _read_score(Path(result_txt))
        tasks.append(
            {
                "domain": domain,
                "task_id": task_id,
                "instruction": _task_instruction(repo_dir, domain, task_id),
                "score": score,
                "passed": score >= 0.999,
                "steps": _distill_traj(example_dir),
                "result_dir": str(example_dir),
            }
        )
    return tasks


def write_outputs(working_dir: Path, subset_path: Path, tasks: list[dict]) -> dict:
    n_total = len(tasks)
    n_pass = sum(1 for t in tasks if t["passed"])
    success_rate = (n_pass / n_total) if n_total else 0.0

    # Per-task trajectories for the feedback agent (multi-trajectory format).
    exec_dir = working_dir / "agent_execution"
    exec_dir.mkdir(parents=True, exist_ok=True)
    for i, t in enumerate(tasks):
        with open(exec_dir / f"execution_q{i}.json", "w", encoding="utf-8") as f:
            json.dump(t, f, indent=2)

    summary = {
        "subset": str(subset_path),
        "n_total": n_total,
        "n_pass": n_pass,
        "success_rate": success_rate,
        "tasks": [
            {"domain": t["domain"], "task_id": t["task_id"], "score": t["score"], "passed": t["passed"]}
            for t in tasks
        ],
    }
    with open(working_dir / "osworld_scores.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


def main() -> int:
    args = parse_args()
    dataset_dir = Path(args.dataset_dir).resolve()
    working_dir = Path(args.working_dir).resolve()
    working_dir.mkdir(parents=True, exist_ok=True)

    _log("=" * 60)
    _log("SIA × OSWorld/Pointer harness runner")
    _log(f"  → dataset_dir: {dataset_dir}")
    _log(f"  → working_dir: {working_dir}")

    repo_dir_env = _env("OSWORLD_REPO_DIR")
    if not repo_dir_env:
        raise SystemExit("OSWORLD_REPO_DIR is not set (path to the osworld-pointer clone).")
    repo_dir = Path(repo_dir_env).resolve()
    if not repo_dir.is_dir():
        raise SystemExit(f"OSWORLD_REPO_DIR does not exist: {repo_dir}")
    python_exe = _env("OSWORLD_PYTHON", sys.executable)

    subset_path, _meta = load_subset(dataset_dir)
    label = _result_label(working_dir)

    apply = _env("OSWORLD_APPLY_OVERRIDES", "1") == "1"
    backups: list[tuple[Path, Path | None]] = []
    try:
        if apply:
            backups = apply_overrides(repo_dir)
        abs_result_dir = run_pointer(repo_dir, python_exe, subset_path, label)
    finally:
        restore_overrides(backups)

    tasks = collect_results(repo_dir, abs_result_dir)
    summary = write_outputs(working_dir, subset_path, tasks)

    _log("=" * 60)
    _log(f"  RESULTS: {summary['n_pass']}/{summary['n_total']} passed "
         f"(success_rate={summary['success_rate']:.3f})")
    for t in summary["tasks"]:
        mark = "PASS" if t["passed"] else "FAIL"
        _log(f"    [{mark}] {t['domain']}/{t['task_id']}  score={t['score']}")
    _log("=" * 60)

    if summary["n_total"] == 0:
        _log("  ✗ No task results were produced — treating the run as a failure.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
