# SIA × Pointer (OSWorld)

An experiment: can **SIA** — a framework that automatically improves AI agent harnesses —
make **Pointer**, a computer-use agent, measurably better on the **OSWorld** benchmark in a
way that *generalizes* rather than just overfits the tasks it's scored on?

This repository is the companion/backup for a write-up of that experiment.

> Blog post: https://x.com/PhilippeMallett/status/2067391571453219237?s=20

## What's in here

| Path | What it is |
| --- | --- |
| [`osworld-sia/`](osworld-sia/) | **Start here.** The bridge and the experiment itself. It wires Pointer's benchmark runner into SIA's self-improvement loop and exposes Pointer's prompts/knowledge as the surface SIA tunes. Full details: [osworld-sia/README.md](osworld-sia/README.md). |
| `osworld-pointer/` | Git submodule — the Pointer harness (a fork of OSWorld's Pointer agent) that actually drives the OSWorld VMs. |
| `sia/` | Git submodule — the SIA self-improvement framework. |

Clone with submodules:

```bash
git clone --recurse-submodules <repo-url>
# or, after a plain clone:
git submodule update --init --recursive
```

## The experiment in one paragraph

Each generation, SIA reads Pointer's failed task trajectories and rewrites the harness's
prompts/knowledge to push the success rate up. The catch: SIA can *game* the metric by
memorizing the exact tasks it is scored on. To separate genuine improvement from overfitting,
the run uses a **held-out split** of OSWorld-Verified (deterministic, seed 42, stratified by
domain): SIA trains on **60 tasks** and is evaluated on **100 tasks it never sees**.

- **Claimed improvement** = the gain SIA reports on the *train* set (overfitting-prone).
- **Actual improvement** = the delta on the *held-out test* set (un-gameable).

The comparison of those two numbers is the headline result.

## Results

The run lives in [`osworld-sia/analysis/run_201/`](osworld-sia/analysis/run_201/). For each
generation (`gen_1` → `gen_3`) it contains the evolved `pointer_overrides/` (the prompts/
knowledge/config SIA rewrote) plus an `improvement.md` documenting what changed each step,
why, and the per-generation success rates. The held-out claimed-vs-actual comparison and the
charts are discussed in the blog post.

## Reproducing

See [osworld-sia/README.md](osworld-sia/README.md) for the full setup (OpenRouter for the
models + AWS EC2 for the VMs), the offline bridge test, the single-task live smoke test, and
how to run the SIA improvement loop.

> Note: the experiment relies on a small opt-in `carry_forward` change to SIA (so multi-file
> harness edits persist across generations), documented in `osworld-sia/README.md`. It is a
> local modification to the `sia` submodule and is not captured by the pinned submodule
> reference.
