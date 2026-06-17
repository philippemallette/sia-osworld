# Pointer harness — architecture & where the levers are

This is a map of the harness you are improving, so you can target edits precisely. You may
edit **any file under `pointer_overrides/`** — the entire Pointer agent package. Each file
there replaces the same-named file in the Pointer package at run time, so you can change the
harness's *reasoning and control flow*, not just its prompts and facts.

## How your edits are applied (read this first)

- Every `.py` file in `pointer_overrides/` is overlaid onto the harness before each run.
- **All-or-nothing safety net:** if *any* file fails to parse as valid Python, NONE of your
  edits are applied and the run silently falls back to the unmodified baseline harness. A
  single syntax error therefore wastes the whole generation — keep every file valid.
- **Cross-file consistency is your responsibility:** the safety net checks syntax, not
  meaning. If you make one file call a new function/attribute, define it (and fix imports and
  signatures) in the file it belongs to, or every task crashes at runtime → 0 passes.
- **Keep public names stable:** modules import each other by name. If you rename a class,
  function, or constant that another file uses, update every caller too.
- Your edits **accumulate across generations** (carry_forward), so each generation builds on
  the last. Make focused, evidence-driven changes rather than sweeping rewrites.

## How Pointer solves one OSWorld task

Pointer is a 4-role state machine driven by Claude. For each task it runs:

```
FEASIBILITY_GATE → PLANNER → EXECUTOR ⇄ (GUI actions on the VM)
                                 ↓
                             VERIFIER → done / failed / (one REPLAN → EXECUTOR)
```

- **Feasibility Gate** — probes the VM read-only and decides feasible vs. infeasible *before*
  acting (OSWorld has deliberately infeasible tasks where the correct answer is to declare
  failure).
- **Planner** — produces an ordered list of outcome-based milestones.
- **Executor** — the workhorse. One LLM context holding GUI tools (click/type/scroll/hotkey/
  open/…) **and** shell/file tools (run_bash/run_python/read_file/write_file/…). GUI actions
  are emitted as `pyautogui` strings the harness runs on the VM.
- **Verifier** — inspects the VM end-state *the way the grader does* (reads files, runs
  shell, parses office docs) and returns done / failed / infeasible; on "failed" it can
  trigger a single replan.

Observation is **pure screenshot** (resized to 1280×720). The model emits click coordinates
directly — there is no accessibility tree.

## The files you can edit (the whole harness)

### Reasoning / behavior — the high-value targets
| File | What it controls |
| --- | --- |
| `prompts.py` | system prompts for all four roles — the biggest behavioral lever (see below) |
| `knowledge.py` | preseeded, OSWorld-specific facts injected into prompts (see below) |
| `agent_executor.py` | the execution loop — how it acts on the VM, recovers from mistakes, decides done/fail; the workhorse |
| `agent_planner.py` | how the task is decomposed into milestones |
| `agent_verifier.py` | how the end-state is checked and when a replan is triggered |
| `agent_feasibility_gate.py` | the feasible/infeasible decision made before acting |
| `llm_context_manager.py` | how conversation history/observations are assembled and truncated per LLM call |
| `tools.py` | the actual tool implementations (click/type/scroll/hotkey/run_bash/run_python/read_file/…) |
| `main.py` | the per-task state machine that wires the four roles together |
| `types.py` | shared dataclasses/enums used across the harness |
| `task_logger.py` | trajectory logging — what you later read back as evidence |

### Infrastructure / plumbing — edit only with a specific, evidence-backed reason
| File | What it does |
| --- | --- |
| `llm_client.py` | dispatches requests to the model API and parses responses |
| `config.py` | provider/model selection |
| `utils.py` | provider routing + key-handling helpers |
| `sia_openrouter.py` | OpenRouter routing (added for this setup) |

These four wire the harness to the model API. If you break them, **every task fails to reach
the model (→ 0 passes)**, and task failures almost never originate here. Leave them unless you
have concrete trajectory evidence pointing at them.

## `pointer_overrides/prompts.py` — your main lever

System-prompt constants (edit the prompt *text*, keep the names):

| Constant | Controls |
| --- | --- |
| `FEASIBILITY_GATE_SYSTEM_PROMPT` | how it judges feasible/infeasible; how hard it probes first |
| `PLANNER_SYSTEM_PROMPT` | milestone decomposition; what "done" means; app-specific strategy |
| `CONSOLIDATED_EXECUTOR_SYSTEM_PROMPT` | **the biggest lever** — GUI-vs-shell policy, how it clicks/types, when it saves files, when it declares done/fail, anti-patterns to avoid |
| `VERIFIER_SYSTEM_PROMPT` | what end-state it checks and how strictly; when to pass vs. replan |
| `GROUNDER_SYSTEM_PROMPT` | currently **unused** by the flow — editing it has no effect |

Also present and embedded into the executor/planner prompts:
- `_APP_KEYBOARD_SHORTCUTS` — per-app keyboard cheatsheet (Chrome, LibreOffice, VLC, files…).
- `_GIMP_KEYBOARD_SHORTCUT` — GIMP-specific shortcuts.

High-leverage policies that usually live here (good places to sharpen):
- "Use the application's real feature; never fake a result (graders read real file/app
  state, not the screen)."
- "After making a change, **save** (Ctrl+S, keep the format) and, when relevant, reopen to
  confirm persistence."
- Save-as / overwrite dialog handling; locale/format gotchas in LibreOffice; precise menu
  paths; loop-avoidance and step budgeting; when to prefer `run_bash` over clicking.

## `pointer_overrides/knowledge.py` — preseeded facts

- `KnowledgeBank._preseed()` is where the static, OSWorld-specific facts are added (home
  directory, the sudo password `osworld-public-evaluation`, "files must be saved to disk",
  app-version quirks, color hex values, …). **Add or refine entries here.**
- Keep the class/method names and signatures (`KnowledgeEntry`, `KnowledgeBank`, `add`,
  `query`, `format_for_prompt`, `get_app_versions`, `_preseed`) — other modules import them.
  You are changing the *facts*, not the structure.

## Reading the evidence each generation

- `agent_execution/execution_q*.json` — one file per task: `instruction`, `score`,
  `passed`, and a distilled `steps` list (each step's `action` + the agent's `response`
  reasoning, screenshots omitted). This is where you see *why* a task failed.
- `results.json` — `success_rate`, `per_domain`, and `failed_tasks`.
- `osworld_scores.json` — the raw per-task pass/fail the evaluator reads.

Tie every edit back to a concrete failure you saw in a trajectory.
