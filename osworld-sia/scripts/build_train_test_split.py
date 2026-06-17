#!/usr/bin/env python3
"""Build a stratified, seeded train/test split of OSWorld-Verified tasks.

Universe  = test_all.json (369, OSWorld-Verified authoritative list)
Runnable  = test_nogdrive.json (361, drops 8 Google-Drive multi_apps tasks)
Solvable  = runnable - test_infeasible.json  (drops infeasible/abstain tasks)
Pool      = Solvable+clean  -> stratified by domain -> TRAIN (60) + TEST (100), disjoint.

Output: train_set.json / test_set.json in the harness subset format {domain: [id,...]}.
Deterministic (seed=42), no train/test overlap, TEST excludes all already-seen tasks.
"""
from __future__ import annotations
import json, random, sys
from pathlib import Path

EVAL = Path("osworld-pointer/evaluation_examples")
OUT = Path("osworld-sia/task/data/public")
SEED = 42
N_TRAIN = 60
N_TEST = 100


def allocate(target: int, weights: dict[str, int], caps: dict[str, int]) -> dict[str, int]:
    """Largest-remainder allocation of ``target`` across keys, proportional to ``weights``,
    capped per-key by ``caps``. Sums to min(target, sum(caps))."""
    keys = list(weights)
    total_w = sum(weights.values()) or 1
    raw = {k: weights[k] / total_w * target for k in keys}
    alloc = {k: min(int(raw[k]), caps[k]) for k in keys}
    short = target - sum(alloc.values())
    order = sorted(keys, key=lambda k: (raw[k] - int(raw[k])), reverse=True)
    i = guard = 0
    while short > 0 and guard < 10000:
        k = order[i % len(keys)]
        if alloc[k] < caps[k]:
            alloc[k] += 1
            short -= 1
        i += 1
        guard += 1
    return alloc


def load(name: str) -> dict:
    return json.loads((EVAL / name).read_text())


# Tasks SIA has ALREADY seen/been tuned on in prior runs (run_10x used subset_medium.json).
# These must never appear in the held-out TEST set, or the generalization measurement is
# contaminated. They are allowed in TRAIN (where already-characterized tasks are fine).
SEEN_SUBSET = OUT / "subset_medium.json"


def main() -> int:
    test_all = load("test_all.json")
    nogdrive = load("test_nogdrive.json")
    infeasible = load("test_infeasible.json")
    seen_ids: set[str] = set()
    if SEEN_SUBSET.is_file():
        seen = json.loads(SEEN_SUBSET.read_text())
        seen_ids = {t for v in seen.values() for t in v}

    # Flatten helpers
    infeasible_ids = {tid for ids in infeasible.values() for tid in ids}

    # Solvable + clean pool, per domain: in nogdrive, not infeasible
    pool: dict[str, list[str]] = {}
    for domain, ids in nogdrive.items():
        clean = [t for t in ids if t not in infeasible_ids]
        if clean:
            pool[domain] = sorted(clean)

    total_clean = sum(len(v) for v in pool.values())
    print("=== POOL (solvable + clean = nogdrive - infeasible) ===")
    print(f"  test_all total      : {sum(len(v) for v in test_all.values())}")
    print(f"  test_nogdrive total : {sum(len(v) for v in nogdrive.values())}")
    print(f"  infeasible total    : {len(infeasible_ids)}")
    print(f"  solvable+clean pool : {total_clean}")
    for d in sorted(pool):
        print(f"    {d:22s}: {len(pool[d])}")

    if total_clean < N_TRAIN + N_TEST:
        print(f"ERROR: pool ({total_clean}) < requested {N_TRAIN}+{N_TEST}={N_TRAIN + N_TEST}")
        return 1

    pool_sizes = {d: len(pool[d]) for d in pool}
    # Allocate TRAIN (proportional to pool), then TEST from the REMAINING per-domain capacity.
    train_alloc = allocate(N_TRAIN, pool_sizes, pool_sizes)
    test_caps = {d: pool_sizes[d] - train_alloc[d] for d in pool}
    test_alloc = allocate(N_TEST, pool_sizes, test_caps)

    rng = random.Random(SEED)
    train: dict[str, list[str]] = {}
    test: dict[str, list[str]] = {}
    for d in sorted(pool):
        ids = pool[d][:]
        rng.shuffle(ids)
        # Held-out integrity: already-seen tasks are eligible for TRAIN only.
        seen_here = [t for t in ids if t in seen_ids]
        unseen_here = [t for t in ids if t not in seen_ids]
        ta = train_alloc[d]
        train_d = seen_here[:ta]
        need = max(0, ta - len(train_d))
        train_d += unseen_here[:need]
        rest_unseen = unseen_here[need:]
        test_d = rest_unseen[: test_alloc[d]]
        tr, te = sorted(train_d), sorted(test_d)
        if tr:
            train[d] = tr
        if te:
            test[d] = te

    n_train = sum(len(v) for v in train.values())
    n_test = sum(len(v) for v in test.values())
    # Overlap + held-out guards
    tr_ids = {t for v in train.values() for t in v}
    te_ids = {t for v in test.values() for t in v}
    assert not (tr_ids & te_ids), "OVERLAP between train and test!"
    assert not (te_ids & seen_ids), "TEST contains already-seen tasks!"

    print("\n=== SPLIT (stratified, seed=42; test excludes already-seen) ===")
    print(f"  TRAIN: {n_train} tasks | TEST: {n_test} tasks | TOTAL: {n_train + n_test}")
    print(f"  train/test overlap: {len(tr_ids & te_ids)} (must be 0)")
    print(f"  already-seen leaked into TEST: {len(te_ids & seen_ids)} (must be 0)")
    print(f"  {'domain':22s} {'train':>6s} {'test':>6s}")
    for d in sorted(pool):
        print(f"  {d:22s} {len(train.get(d, [])):>6d} {len(test.get(d, [])):>6d}")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "train_set.json").write_text(json.dumps(train, indent=2) + "\n")
    (OUT / "test_set.json").write_text(json.dumps(test, indent=2) + "\n")
    print(f"\n  wrote {OUT/'train_set.json'} and {OUT/'test_set.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
