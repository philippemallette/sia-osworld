#!/usr/bin/env python3
"""Validate the SIA-side wiring of the OSWorld bridge — no keys, no VMs, no network.

Confirms that SIA can actually load this task + profiles, that the directory
``agent_reference`` resolves with ``carry_forward`` on, that the required task files are
present, and that the meta prompt builds. Run it after editing the bridge:

    python osworld-sia/scripts/validate_wiring.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

OSWORLD_SIA = Path(__file__).resolve().parents[1]
WORKSPACE = OSWORLD_SIA.parent
SIA_REPO = WORKSPACE / "sia"

# Make the (patched, local) sia package importable regardless of cwd.
sys.path.insert(0, str(SIA_REPO))
# Profiles + providers live next to this bridge.
os.environ["SIA_PROFILES_DIR"] = str(OSWORLD_SIA / "profiles")
os.environ["SIA_PROVIDERS_DIR"] = str(OSWORLD_SIA / "providers")


def main() -> int:
    from sia.agent_reference import resolve_agent_reference
    from sia.layout import TaskLayout, resolve_task_dir
    from sia.profiles import load_meta_agent_profile, load_target_agent_profile
    from sia.prompts import build_meta_prompt
    from sia.run_setup import load_task_files

    task_dir, shared_dir = resolve_task_dir(None, str(OSWORLD_SIA / "task"))
    print(f"task_dir   = {task_dir}")
    print(f"shared_dir = {shared_dir}")

    target = load_target_agent_profile("osworld-pointer-target")
    meta = load_meta_agent_profile("osworld-meta")
    print(f"target profile: model={target.model} provider={target.provider.provider_id} "
          f"ref.kind={target.agent_reference.kind} carry_forward={target.agent_reference.carry_forward}")
    print(f"meta profile:   impl={meta.agent_impl} model={meta.model} provider={meta.provider.provider_id} "
          f"base_url={meta.provider.base_url}")

    assert target.agent_reference.kind == "dir", "expected a directory agent_reference"
    assert target.agent_reference.carry_forward is True, "carry_forward must be enabled"
    # Default improvement agent runs on OpenRouter (OpenAI-compatible) via PydanticAI.
    assert meta.agent_impl == "pydantic-ai"
    assert meta.provider.provider_id == "openrouter"
    assert meta.provider.client_kind == "openai"
    assert meta.provider.base_url and "openrouter.ai" in meta.provider.base_url

    layout = TaskLayout(task_dir, shared_dir)
    resolved = resolve_agent_reference(target.agent_reference, layout)
    print(f"resolved ref: entrypoint={resolved.entrypoint} carry_forward={resolved.carry_forward}")
    print(f"  ref_dir      = {resolved.ref_dir}")
    print(f"  requirements = {resolved.requirements}")

    assert resolved.ref_dir is not None and resolved.ref_dir.is_dir()
    assert (resolved.ref_dir / "target_agent.py").is_file(), "entrypoint missing"
    assert (resolved.ref_dir / "pointer_overrides" / "prompts.py").is_file()
    assert (resolved.ref_dir / "pointer_overrides" / "knowledge.py").is_file()
    assert resolved.carry_forward is True
    assert resolved.inline_seed is None, "directory references are read from disk, not inlined"

    task_files = load_task_files(task_dir, shared_dir, resolved)
    assert task_files.task_md and "Improve the Pointer" in task_files.task_md
    assert task_files.sample_task_descriptions
    assert task_files.reference_target_agent_py == "", "dir ref should not inline a seed"
    print(f"task.md chars={len(task_files.task_md)}  sample_desc chars={len(task_files.sample_task_descriptions)}")

    prompt = build_meta_prompt(
        task_files,
        target.model,
        "/tmp/gen_1",
        provider=target.provider,
        reference_dir="/tmp/gen_1",
        focus="harness",
    )
    assert "target_agent.py" in prompt and "Improve the Pointer" in prompt
    print(f"meta prompt builds: {len(prompt)} chars")

    print("\n✓ SIA wiring OK — task, profiles, carry_forward reference, and meta prompt all load.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
