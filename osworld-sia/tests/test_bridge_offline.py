"""Offline end-to-end test of the SIA↔OSWorld bridge (no VMs, no model calls, no keys).

Drives ``harness/target_agent.py`` against the mock runner and asserts that scores,
per-task trajectories, and ``evaluate.py``'s ``results.json`` all come out right.

Run with:  python -m pytest osworld-sia/tests/test_bridge_offline.py -q
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET_AGENT = ROOT / "harness" / "target_agent.py"
EVALUATE = ROOT / "task" / "data" / "public" / "evaluate.py"
MOCK_RUNNER = ROOT / "mock" / "run_multienv_pointer_mock.py"

SUBSET = {"os": ["task-aaa", "task-bbb"], "chrome": ["task-ccc"]}


def _load_target_agent_module():
    spec = importlib.util.spec_from_file_location("sia_osworld_target_agent", TARGET_AGENT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_fake_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "osworld_repo"
    examples = repo / "evaluation_examples" / "examples"
    for domain, ids in SUBSET.items():
        (examples / domain).mkdir(parents=True, exist_ok=True)
        for tid in ids:
            (examples / domain / f"{tid}.json").write_text(
                json.dumps({"id": tid, "instruction": f"Do the {domain} thing for {tid}."}),
                encoding="utf-8",
            )
    return repo


def test_bridge_offline_end_to_end(tmp_path: Path) -> None:
    repo = _make_fake_repo(tmp_path)
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir()
    subset_path = dataset_dir / "subset.json"
    subset_path.write_text(json.dumps(SUBSET), encoding="utf-8")

    working_dir = tmp_path / "runs" / "run_1" / "gen_1"
    working_dir.mkdir(parents=True)

    env = {
        "OSWORLD_REPO_DIR": str(repo),
        "OSWORLD_PYTHON": sys.executable,
        "OSWORLD_RUNNER": str(MOCK_RUNNER),  # absolute path overrides the repo-relative default
        "OSWORLD_APPLY_OVERRIDES": "0",  # no real Pointer package to overlay
        "OSWORLD_NUM_ENVS": "1",
        "OSWORLD_MODEL_LABEL": "mock-model",
        "OSWORLD_MOCK_PASS_IDS": "task-aaa,task-ccc",  # force 2 of 3 to pass
        "PATH": __import__("os").environ.get("PATH", ""),
    }

    proc = subprocess.run(
        [sys.executable, str(TARGET_AGENT), "--dataset_dir", str(dataset_dir), "--working_dir", str(working_dir)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, f"target_agent failed:\n{proc.stdout}\n{proc.stderr}"

    # Scores summary
    scores = json.loads((working_dir / "osworld_scores.json").read_text())
    assert scores["n_total"] == 3
    assert scores["n_pass"] == 2
    assert abs(scores["success_rate"] - 2 / 3) < 1e-9

    # Per-task distilled trajectories
    exec_dir = working_dir / "agent_execution"
    traj_files = sorted(exec_dir.glob("execution_q*.json"))
    assert len(traj_files) == 3
    one = json.loads(traj_files[0].read_text())
    assert "instruction" in one and one["instruction"]
    assert isinstance(one["steps"], list) and one["steps"]

    # evaluate.py → results.json
    ev = subprocess.run(
        [sys.executable, str(EVALUATE), "--gen-dir", str(working_dir)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert ev.returncode == 0, f"evaluate failed:\n{ev.stdout}\n{ev.stderr}"
    results = json.loads((working_dir / "results.json").read_text())
    assert results["n_total"] == 3
    assert results["n_pass"] == 2
    assert abs(results["success_rate"] - 2 / 3) < 1e-9
    assert set(results["per_domain"].keys()) == {"os", "chrome"}
    assert results["failed_tasks"] == ["os/task-bbb"]


def test_apply_and_restore_overrides(tmp_path: Path) -> None:
    """Real-mode overlay: pointer_overrides/*.py replace the clone's files, then restore."""
    mod = _load_target_agent_module()

    pkg = tmp_path / "clone" / "mm_agents" / "pointer"
    pkg.mkdir(parents=True)
    (pkg / "prompts.py").write_text("ORIGINAL prompts", encoding="utf-8")
    (pkg / "knowledge.py").write_text("ORIGINAL knowledge", encoding="utf-8")
    (pkg / "config.py").write_text("ORIGINAL config", encoding="utf-8")  # now an override
    (pkg / "__init__.py").write_text("ORIGINAL init", encoding="utf-8")  # excluded (dunder)

    backups = mod.apply_overrides(tmp_path / "clone")

    # The whole harness is overlaid now, so every override file is replaced ...
    assert (pkg / "prompts.py").read_text(encoding="utf-8") != "ORIGINAL prompts"
    assert (pkg / "knowledge.py").read_text(encoding="utf-8") != "ORIGINAL knowledge"
    assert (pkg / "config.py").read_text(encoding="utf-8") != "ORIGINAL config"
    assert (pkg / "prompts.py.sia_bak").exists()
    assert (pkg / "config.py.sia_bak").exists()
    # ... while files the overlay deliberately excludes (dunder files) are left untouched.
    assert (pkg / "__init__.py").read_text(encoding="utf-8") == "ORIGINAL init"

    mod.restore_overrides(backups)

    # The clone is byte-for-byte back to where it started, with no backups left behind.
    assert (pkg / "prompts.py").read_text(encoding="utf-8") == "ORIGINAL prompts"
    assert (pkg / "knowledge.py").read_text(encoding="utf-8") == "ORIGINAL knowledge"
    assert (pkg / "config.py").read_text(encoding="utf-8") == "ORIGINAL config"
    assert not (pkg / "prompts.py.sia_bak").exists()
    assert not (pkg / "knowledge.py.sia_bak").exists()
    assert not (pkg / "config.py.sia_bak").exists()


def test_broken_override_falls_back_to_baseline(tmp_path: Path, monkeypatch) -> None:
    """If an override is invalid Python, overlay NOTHING (run baseline) instead of crashing."""
    mod = _load_target_agent_module()

    pkg = tmp_path / "clone" / "mm_agents" / "pointer"
    pkg.mkdir(parents=True)
    (pkg / "prompts.py").write_text("ORIGINAL prompts", encoding="utf-8")
    (pkg / "knowledge.py").write_text("ORIGINAL knowledge", encoding="utf-8")

    # Point the module's OVERRIDES_DIR at a temp dir with one BROKEN override.
    bad_overrides = tmp_path / "overrides"
    bad_overrides.mkdir()
    (bad_overrides / "prompts.py").write_text("def oops(:\n  syntax error", encoding="utf-8")
    (bad_overrides / "knowledge.py").write_text("VALID = 1", encoding="utf-8")
    monkeypatch.setattr(mod, "OVERRIDES_DIR", bad_overrides)

    backups = mod.apply_overrides(tmp_path / "clone")

    # Nothing overlaid, no backups, clone files untouched → baseline harness runs.
    assert backups == []
    assert (pkg / "prompts.py").read_text(encoding="utf-8") == "ORIGINAL prompts"
    assert (pkg / "knowledge.py").read_text(encoding="utf-8") == "ORIGINAL knowledge"
    assert not (pkg / "prompts.py.sia_bak").exists()
