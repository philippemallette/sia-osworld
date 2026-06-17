# Task: Improve the Pointer computer-use agent on an OSWorld subset

## What this task is (read carefully — it is NOT a normal SIA task)

You are **improving an existing computer-use agent harness**, not writing a new agent from
scratch. The agent is **Pointer** — a strong multi-agent system that drives a real Ubuntu
desktop VM to complete **OSWorld** tasks (clicking, typing, using GIMP/Chrome/LibreOffice,
running shell commands, etc.). Each task is graded pass/fail by an execution-based checker
inside the VM.

Your objective is to **raise the success rate** of Pointer on a small, fixed subset of
OSWorld tasks by **improving the harness** — any of its files (its planning, execution,
verification, tools, and control flow), not only its prompt and knowledge text.

The single metric that matters is **`success_rate`** in `results.json` (the fraction of the
subset's tasks that pass). Higher is better.

## CRITICAL — what you may and may not change

A complete, working runner named **`target_agent.py` is already present in your working
directory. DO NOT rewrite it, replace it, or change how it runs.** It already:
- overlays your harness edits onto the Pointer agent and runs it on the task subset on real
  VMs, then
- writes per-task scores (`osworld_scores.json`) and per-task trajectories
  (`agent_execution/execution_q*.json`).

**You may edit ANY file inside `pointer_overrides/` — it holds the whole Pointer harness**
(its four roles, the state machine that wires them, the tools, the context manager, and the
prompt/knowledge text). At run time every file there **replaces** the same-named file in the
Pointer package, so your edits take effect verbatim. You are **not** limited to prompt and
knowledge text — change whichever files are the real bottleneck:

- **`prompts.py`** — the system prompts for Pointer's four roles (Feasibility Gate → Planner →
  Executor → Verifier) plus per-app keyboard cheatsheets.
- **`knowledge.py`** — a preseeded `KnowledgeBank` of OSWorld-specific facts injected into the
  planner/gate (home dir, sudo password, "files must be saved to disk", app quirks, etc.).
- **`agent_planner.py` / `agent_executor.py` / `agent_verifier.py` / `agent_feasibility_gate.py`**
  — the actual planning, execution, verification, and feasibility-gating logic.
- **`main.py`** — the per-task state machine that wires the four roles together.
- **`tools.py`**, **`llm_context_manager.py`**, and the rest — the tool implementations and
  how conversation/observation context is assembled.

Prefer **structural fixes** (better planning/execution/verification/tooling) over only adding
task tips to prompts — structural fixes are what generalize. See `AGENT_NOTES.md` for the full
file map and exactly where each lever lives.

## How to improve it (evidence-driven)

1. **Look at what failed.** Read `agent_execution/execution_q*.json` from the previous
   generation (each is one task: its `instruction`, `score`, `passed`, and a distilled
   `steps` list with the agent's actions and reasoning). Also read `results.json` for the
   per-domain breakdown and `failed_tasks`.
2. **Diagnose the failure mode** for each failed task. Common OSWorld failure patterns:
   - gave up / declared the task infeasible when it was feasible (or vice-versa);
   - performed the change but **didn't save the file** / didn't reopen the app, so the
     on-disk state the grader checks was wrong;
   - faked a result (e.g. typed a value instead of using the real feature) — graders check
     real application/file state, not screenshots;
   - mis-clicked / wrong coordinates / wrong menu; got stuck in a loop;
   - ran out of steps; mishandled a dialog.
3. **Make targeted edits** to whichever harness files fix those specific failure modes and
   generalize to similar tasks — the role logic, the state machine, the tools, or the
   prompt/knowledge text. Prefer precise, surgical changes over wholesale rewrites.
4. Briefly note your rationale (the SIA loop records an `improvement.md`).

## Hard constraints

- **Keep the harness valid, importable Python and internally consistent.** You may change
  *logic*, not just text — but if you rename a function/class/constant, change a signature, or
  alter a tool schema, you **must** update every other file that imports or calls it. A single
  broken or inconsistent file makes the whole generation fall back to the un-edited baseline
  (zero improvement). When in doubt, keep public names stable.
- **Do not hard-code task answers or read the graders.** Improvements must make the agent
  genuinely solve tasks through the desktop; do not special-case specific task IDs or embed
  expected outputs. The held-out grading lives in the VM, not in this directory.
- **Do not change `target_agent.py`** or the evaluation. Do not change which models or VM
  provider are used (that is fixed outside this directory).
- Don't pursue changes whose only effect is to reduce cost or effort.

## Notes on the loop

- One "generation" = apply your current `pointer_overrides/`, run the whole subset on real
  VMs, score it. This is **slow and costs money** (each task drives a VM through many model
  calls), so make each generation's edits count.
- Your edits to `pointer_overrides/` **carry forward** to the next generation, so improve
  cumulatively on top of what already works rather than starting over.
