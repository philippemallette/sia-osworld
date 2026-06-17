#!/usr/bin/env python3
"""Cut the 100-task held-out test set down to a representative 50.

Stratified largest-remainder down-sample of the EXISTING test_set (so it stays disjoint
from train and never touches an already-seen task). Deterministic (seed=42). Preserves
domain proportions as closely as possible. Writes:
  - test_set_100.json  (backup of the original 100)
  - test_set.json      (the new 50)
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

PUB = Path("osworld-sia/task/data/public")
SRC = PUB / "test_set.json"
N_TARGET = 50
SEED = 42

full = json.loads(SRC.read_text())
total = sum(len(v) for v in full.values())
assert total == 100, f"expected 100, got {total}"

# Proportional quotas with largest-remainder rounding to hit exactly N_TARGET.
domains = sorted(full)  # stable order
raw = {d: len(full[d]) / total * N_TARGET for d in domains}
floor = {d: math.floor(raw[d]) for d in domains}
allocated = sum(floor.values())
remainder = N_TARGET - allocated
# distribute leftover by largest fractional remainder, tie-break by larger domain then name
order = sorted(domains, key=lambda d: (-(raw[d] - floor[d]), -len(full[d]), d))
quota = dict(floor)
for d in order[:remainder]:
    quota[d] += 1

rng = random.Random(SEED)
out: dict[str, list[str]] = {}
for d in domains:
    ids = sorted(full[d])
    rng.shuffle(ids)
    out[d] = sorted(ids[: quota[d]])

n_out = sum(len(v) for v in out.values())
assert n_out == N_TARGET, f"got {n_out}"

# Verify subset + disjointness preserved
full_pairs = {(d, t) for d, v in full.items() for t in v}
out_pairs = {(d, t) for d, v in out.items() for t in v}
assert out_pairs <= full_pairs, "new set must be a subset of the original test set"

# Cross-check vs train (must stay 0 overlap)
train = json.loads((PUB / "train_set.json").read_text())
train_pairs = {(d, t) for d, v in train.items() for t in v}
overlap = out_pairs & train_pairs

(PUB / "test_set_100.json").write_text(json.dumps(full, indent=2))
SRC.write_text(json.dumps(out, indent=2))

print(f"NEW test_set: {n_out} tasks (was {total}); train/test overlap: {len(overlap)}")
print(f"{'domain':22s} {'old':>4s} {'new':>4s}")
for d in domains:
    print(f"  {d:20s} {len(full[d]):>4d} {len(out[d]):>4d}")
print("backup written: test_set_100.json")
