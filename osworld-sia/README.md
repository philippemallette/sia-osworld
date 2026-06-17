# SIA × OSWorld (Pointer harness)

Use **SIA** to iteratively improve the **Pointer** computer-use agent on a chosen subset of
the **OSWorld** benchmark. SIA's improvement agent reads Pointer's failed task trajectories
each generation and rewrites the harness's prompts/knowledge to push the success rate up.

This directory is the bridge. It does **not** modify Pointer's logic — it wires Pointer's
benchmark runner into SIA's self-improvement loop and exposes the harness's prompts/knowledge
as the thing SIA tunes.

```mermaid
flowchart LR
    subgraph SIA["SIA self-improvement loop"]
        M["meta / feedback agent<br/>(OpenRouter)"] -->|edits| H["pointer_overrides/<br/>prompts.py · knowledge.py"]
        H --> T["target_agent.py<br/>(fixed runner)"]
        T -->|success_rate + trajectories| M
    end
    T -->|overlay + run subset| P["Pointer harness<br/>(osworld-pointer clone)"]
    P -->|drives| VM["OSWorld VMs<br/>(AWS EC2)"]
    VM -->|per-task result.txt| T
```

## Layout

```
osworld-sia/
  task/data/public/task.md          # instructions to SIA's improvement agent
  task/data/public/evaluate.py      # osworld_scores.json -> results.json (success_rate)
  task/data/public/subset.json      # the eval subset (5 tasks: os + chrome)
  task/data/public/subset_smoke.json# 1 task, for the first live smoke test
  task/reference/SAMPLE_TASK_DESCRIPTIONS.md
  _shared/sample_agent_execution.json
  harness/                          # the agent_reference SIA seeds + carries forward
    target_agent.py                 # FIXED runner (SIA does not rewrite it)
    pointer_overrides/              # THE IMPROVABLE SURFACE
      prompts.py                    #   4 role system prompts + keyboard cheatsheets
      knowledge.py                  #   preseeded OSWorld KnowledgeBank
    AGENT_NOTES.md                  # architecture map for the improvement agent
    requirements.txt                # (empty — runner is stdlib-only)
  profiles/
    osworld-pointer-target.json     # target profile -> ../harness (carry_forward: true)
    osworld-meta.json               # SIA improvement agent (OpenRouter via PydanticAI)
    osworld-meta-anthropic.json     # alternative: Claude-direct improvement agent
  providers/
    openrouter.json                 # OpenRouter (OpenAI-compatible) for the SIA agent
  apply_pointer_patches.py          # OpenRouter provider patch for the clone (git-apply)
  patches/pointer_openrouter.patch  # the clone diff (reproducible)
  mock/run_multienv_pointer_mock.py # offline fake runner (no VM/keys) for testing
  tests/                            # offline tests (bridge + OpenRouter routing/client)
  setup.sh · .env.example · README.md
```

The companion clone lives at `../osworld-pointer` (already cloned).

## How it maps onto SIA

| SIA concept | Here |
| --- | --- |
| Target agent (`target_agent.py`) | a fixed runner that overlays the harness edits, runs Pointer on the subset, and emits scores + distilled trajectories |
| `agent_reference` (dir, `carry_forward: true`) | `harness/` — `prompts.py`/`knowledge.py` are improved and **persist across generations** |
| `evaluate.py` → `results.json` | aggregates per-task `result.txt` into **`success_rate`** (the metric) |
| Meta / feedback agent | reads the failed trajectories and rewrites `pointer_overrides/*` |

> **SIA change required:** directory references normally reset every generation. We added an
> opt-in `carry_forward` flag (in `sia/agent_reference.py` + `sia/orchestrator.py`, covered by
> tests) so multi-file harness edits accumulate. Default behavior is unchanged.

## Model backend: OpenRouter (default)

Pointer is built on the **Anthropic Messages API**. OpenRouter exposes an
Anthropic-compatible Messages endpoint (`/api/v1/messages`) **and** supports Anthropic
`cache_control` prompt caching, so Pointer runs through OpenRouter with the same Anthropic
SDK — we just route off the Anthropic-proprietary request params (effort beta / adaptive
thinking) that OpenRouter doesn't accept. OpenRouter also doesn't throttle the way a single
Anthropic key does, which is why it's the default here. VMs still run on **AWS**; the model
API and the VM provider are fully decoupled.

SIA's own improvement agent also runs on OpenRouter (OpenAI-compatible endpoint via the
PydanticAI impl), so the **entire experiment needs only an `OPENROUTER_API_KEY`** — no
Anthropic or Bedrock account required.

- Pointer side: `POINTER_API_PROVIDER=openrouter` + `OPENROUTER_API_KEY`, model slugs via
  `POINTER_*_MODEL` (e.g. `anthropic/claude-sonnet-4.6`). Alternatives: `anthropic`
  (direct) or `bedrock` — see `.env.example`.
- SIA side: the `osworld-meta` profile (PydanticAI + `openrouter` provider). A Claude-direct
  alternative is `osworld-meta-anthropic`.

Keep concurrency low (`OSWORLD_NUM_ENVS=1`) and pick a cheaper executor slug to leave SIA
headroom to show improvement.

## Prerequisites

- An **OpenRouter API key** (`OPENROUTER_API_KEY`) with access to the model slugs you set in
  `.env` (e.g. `anthropic/claude-sonnet-4.6`). This single key covers both Pointer's calls
  and SIA's improvement agent.
- An **AWS account** set up for OSWorld's EC2 provider: credentials + `AWS_SUBNET_ID` +
  `AWS_SECURITY_GROUP_ID` (see the OSWorld AWS guide in the clone).
- Optional: a **parallel.ai** key (otherwise the web tools are stubbed; harmless).

## Setup

```bash
# 0. (already done) git clone https://github.com/Pointer-so/OSWorld osworld-pointer

# 1. clone env + deps + OpenRouter patch
bash osworld-sia/setup.sh

# 2. SIA itself, from the (patched) source. PydanticAI drives the OpenRouter improvement
#    agent; include [claude] too if you want the Anthropic-direct meta alternative.
cd sia
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[pydantic-ai]'
cd ..

# 3. fill in credentials
cp osworld-sia/.env.example osworld-sia/.env   # edit it
```

## 1) Verify the bridge offline (no keys, no VMs)

```bash
python -m pytest osworld-sia/tests -q
```

This drives `target_agent.py` + `evaluate.py` against the mock runner and asserts the
scores/trajectories/`results.json` pipeline works.

## 2) Live single-task smoke test (one VM boot)

Confirms AWS + OpenRouter + Pointer end-to-end on the lightest task, **without** SIA:

```bash
set -a; source osworld-sia/.env; set +a
export OSWORLD_SUBSET="$PWD/osworld-sia/task/data/public/subset_smoke.json"
python osworld-sia/harness/target_agent.py \
  --dataset_dir "$PWD/osworld-sia/task/data/public" \
  --working_dir "/tmp/osworld_smoke/gen_1"
cat /tmp/osworld_smoke/gen_1/osworld_scores.json
```

## 3) Run the SIA improvement loop

```bash
cd sia && source .venv/bin/activate
set -a; source ../osworld-sia/.env; set +a

SIA_PROFILES_DIR=../osworld-sia/profiles \
SIA_PROVIDERS_DIR=../osworld-sia/providers \
sia run \
  --task_dir ../osworld-sia/task \
  --target-agent-profile osworld-pointer-target \
  --meta-agent-profile osworld-meta \
  --max_gen 3 --run_id 1
```

Watch it live at http://127.0.0.1:8000 (the dashboard auto-starts). Per generation you get
`runs/run_1/gen_N/`: the edited `pointer_overrides/`, `agent_execution/execution_q*.json`
(per-task trajectories), `osworld_scores.json`, `results.json`, and `improvement.md`.

Track **`success_rate`** in each `results.json` (and the dashboard's accuracy-across-
generations chart) to see whether SIA improved the harness.

## Cost & safety

- Each generation runs the **whole subset on real VMs** through many model calls — minutes
  and real $ per generation. Start with `subset_smoke.json` and `--max_gen 2`.
- The improvement agent may only edit `pointer_overrides/`; it is told not to touch the
  runner, the evaluator, or hard-code task answers (see `task/data/public/task.md`).
- To undo the clone patch: `python osworld-sia/apply_pointer_patches.py --revert`.

## Tuning the experiment

- **Subset:** edit `subset.json` (any `{domain: [task_id]}` from
  `osworld-pointer/evaluation_examples/examples/`). `os` and `chrome` are the lightest.
- **Improvement agent:** `profiles/osworld-meta.json` (OpenRouter model slug), or switch to
  `osworld-meta-anthropic` for Claude-direct.
- **Models/effort/steps:** `POINTER_*` env vars and `OSWORLD_MAX_STEPS` in `.env`.
- **Widen what SIA tunes:** add more files (e.g. a curated `config.py`) to
  `harness/pointer_overrides/` — `target_agent.py` overlays every `.py` it finds there.
