"""Fold datasets for the variant study: DB mutants or hard-mode mutants, same split and draw."""

from __future__ import annotations

import random

from ..data import Dataset, load_mutations
from ..splits import FOLDS, load_split, split_key
from .hardmode import hard_pairs

MODES = ("db", "hard")


def pairs(mode: str, fmt: str, level: str) -> list[tuple[str, str]]:
    if mode == "db":
        return load_mutations(fmt, level)
    if mode == "hard":
        return list(hard_pairs(fmt, level))
    raise ValueError(f"mode must be one of {MODES}, got {mode!r}")


def make_dataset(mode: str, fmt: str, level: str, rate: float, seed: int, fold: str) -> Dataset:
    """Same construction as `splits.make_fold_dataset`, with the mutant source chosen by mode.

    For mode `db` the result equals `make_fold_dataset` (tested)."""
    if fold not in FOLDS:
        raise ValueError(f"fold must be one of {FOLDS}, got {fold!r}")
    if seed < 1:
        raise ValueError("seed must be >= 1")
    assign = load_split()[fmt]
    ps = pairs(mode, fmt, level)
    idx = sorted((i for i, (o, _) in enumerate(ps) if assign[o] == fold),
                 key=lambda i: (split_key(ps[i][0]), i))
    k = round(rate * len(idx))
    picked = set(random.Random(seed).sample(range(len(idx)), k))
    rows = tuple(ps[i][1] if j in picked else ps[i][0] for j, i in enumerate(idx))
    clean = tuple(ps[i][0] for i in idx)
    return Dataset(fmt, level, rate, seed, rows, clean, tuple(idx), fold)
