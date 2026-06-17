"""Standalone resilience check for the SIA improver retry (run on the host venv).

Simulates the exact run_101 failure mode (Kimi returns an empty/truncated body ->
JSONDecodeError) and proves the retry wrapper keeps the run alive, while genuine logic
errors still surface and persistent failures stop after a bounded number of attempts.

Usage (on host):  ~/sia/.venv/bin/python ~/sia/check_improver_resilience.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile

import pydantic_ai

from sia.agent_impls import pydantic_ai as impl


class _Result:
    output = "ok"


def _make_flaky_agent(fail_times: int, exc: Exception):
    """An Agent whose .run() raises `exc` the first `fail_times` calls, then succeeds."""
    state = {"n": 0}

    class _Agent:
        def __init__(self, *a, **k):
            pass

        async def run(self, *a, **k):
            state["n"] += 1
            if state["n"] <= fail_times:
                raise exc
            return _Result()

    return _Agent, state


async def _run_once(agent_cls):
    pydantic_ai.Agent = agent_cls  # what run_agent_pydantic_ai imports lazily
    with tempfile.TemporaryDirectory() as d:
        await impl.run_agent_pydantic_ai(agent_cls(), "5", "improve the harness", d)


async def main() -> int:
    # Speed up: stub the backoff sleep WITHOUT recursing into the patched name.
    _real_sleep = asyncio.sleep

    async def _fast_sleep(*_a, **_k):
        await _real_sleep(0)

    impl.asyncio.sleep = _fast_sleep  # type: ignore[assignment]

    json_err = json.JSONDecodeError("Expecting value", "doc", 0)  # the run_101 crash

    # 1) Transient (empty/truncated body) twice, then success -> run SURVIVES.
    agent_cls, state = _make_flaky_agent(2, json_err)
    await _run_once(agent_cls)
    assert state["n"] == 3, f"expected 2 retries then success, got {state['n']} calls"
    print(f"✓ transient JSONDecodeError retried and recovered (took {state['n']} attempts)")

    # 2) Persistent transient failure -> stops after the bounded attempts (no infinite loop).
    agent_cls, state = _make_flaky_agent(99, json_err)
    try:
        await _run_once(agent_cls)
        print("✗ expected persistent failure to raise"); return 1
    except json.JSONDecodeError:
        assert state["n"] == impl._AGENT_RUN_MAX_ATTEMPTS, state["n"]
        print(f"✓ persistent failure stopped after {state['n']} bounded attempts (no hang)")

    # 3) Genuine logic error (e.g. NameError) -> raised immediately, NOT retried.
    agent_cls, state = _make_flaky_agent(99, NameError("name 'x' is not defined"))
    try:
        await _run_once(agent_cls)
        print("✗ expected logic error to raise"); return 1
    except NameError:
        assert state["n"] == 1, f"logic error should not retry, got {state['n']} calls"
        print("✓ logic error surfaced immediately (1 attempt, no wasted retries)")

    print("\nALL RESILIENCE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
