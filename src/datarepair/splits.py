"""Frozen 2-fold split of each format's originals (docs/SPLIT_DESIGN.md, DECISIONS D-036).

Every dataset of a format is built from the same originals, so the unit of the split is the
distinct original string. Originals are ordered by `sha256("split-v1|" + text)` and assigned
greedily to the fold with fewer rows so far (ties go to A). Duplicated originals stay together
because the assignment is keyed by text. `random.Random` is deliberately not used: its `sample`
has a prefix property and would reproduce a seed's corrupted set.

The assignment is committed in `splits/split_v1.json`; `load_split` checks the file against a
fresh computation so the split cannot drift silently.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from functools import cache
from pathlib import Path

from .data import ARTIFACT, LEVELS, Dataset, load_mutations
from .formats import MUTATED_FORMATS

SPLIT_VERSION = "split-v1"
FOLDS = ("A", "B")
SPLIT_FILE = Path(__file__).resolve().parents[2] / "splits" / "split_v1.json"


def split_key(text: str) -> str:
    """Hash that fixes an original's position in the assignment order."""
    return hashlib.sha256(f"{SPLIT_VERSION}|{text}".encode()).hexdigest()


def compute_split(originals: list[str]) -> dict[str, str]:
    """Map each distinct original to fold A or B, balancing row counts."""
    counts = Counter(originals)
    rows = dict.fromkeys(FOLDS, 0)
    out: dict[str, str] = {}
    for text in sorted(counts, key=split_key):
        fold = min(FOLDS, key=lambda f: (rows[f], f))
        out[text] = fold
        rows[fold] += counts[text]
    return out


def originals(fmt: str) -> list[str]:
    """The DB originals of a format (one per DB row). Identical across levels (tested)."""
    return [o for o, _ in load_mutations(fmt, LEVELS[0])]


def compute_all() -> dict[str, dict[str, str]]:
    return {fmt: compute_split(originals(fmt)) for fmt in MUTATED_FORMATS}


def write_split(path: Path = SPLIT_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": SPLIT_VERSION, "folds": compute_all()}
    path.write_text(json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                    encoding="utf-8")


@cache
def load_split(path: Path = SPLIT_FILE) -> dict[str, dict[str, str]]:
    """The committed assignment, verified against a fresh computation."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload["version"] != SPLIT_VERSION:
        raise ValueError(f"split file version {payload['version']} != {SPLIT_VERSION}")
    folds = payload["folds"]
    if folds != compute_all():
        raise ValueError("committed split differs from the computed split")
    return folds


def fold_of(fmt: str, text: str) -> str:
    return load_split()[fmt][text]


def make_fold_dataset(
    fmt: str, level: str, rate: float, seed: int, fold: str, root: Path = ARTIFACT
) -> Dataset:
    """Mixed dataset built from one fold's originals only.

    Rows are in canonical order (split hash, then DB index), so the order carries no information
    about which rows were corrupted. `round(rate * n_fold)` rows use their mutated text; which
    ones is drawn with `random.Random(seed)` over the fold's rows. `make_dataset` is unchanged so
    the Phase 1 numbers stay reproducible.
    """
    if fold not in FOLDS:
        raise ValueError(f"fold must be one of {FOLDS}, got {fold!r}")
    if not 0.0 <= rate <= 1.0:
        raise ValueError(f"rate must be in [0, 1], got {rate}")
    if seed < 1:
        raise ValueError("seed must be >= 1")
    assign = load_split()[fmt]
    pairs = load_mutations(fmt, level, root)
    idx = sorted((i for i, (o, _) in enumerate(pairs) if assign[o] == fold),
                 key=lambda i: (split_key(pairs[i][0]), i))
    k = round(rate * len(idx))
    picked = set(random.Random(seed).sample(range(len(idx)), k))
    rows = tuple(pairs[i][1] if j in picked else pairs[i][0] for j, i in enumerate(idx))
    clean = tuple(pairs[i][0] for i in idx)
    return Dataset(fmt, level, rate, seed, rows, clean, tuple(idx), fold)


if __name__ == "__main__":
    write_split()
    for fmt, assign in load_split().items():
        c = Counter(assign[o] for o in originals(fmt))
        print(fmt, dict(sorted(c.items())))
