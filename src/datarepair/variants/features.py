"""Masked exact-character examples with context features (docs/VARIANT_STUDY.md).

Every character position of a row is one example. The target character is masked: no feature
reads it. Features: character and class at offsets -2, -1, +1, +2 (BOS/EOS outside the row),
position from start and from end (clamped), and field coordinates, where fields are runs of
alphanumeric characters and the masked position counts as alphanumeric.
"""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

BOS, EOS = "<s>", "</s>"
POS_CLAMP = 40
FIELD_CLAMP = 10
CLASSES = ("d", "l", "u", "o")
OFFSETS = (-2, -1, 1, 2)


def char_class(c: str) -> str:
    if c in (BOS, EOS):
        return c
    if c.isdigit():
        return "d"
    if c.isalpha():
        return "l" if c.islower() else "u"
    return "o"


class Ctx(NamedTuple):
    start: int
    end: int
    l2: str
    l1: str
    r1: str
    r2: str
    k_l2: str
    k_l1: str
    k_r1: str
    k_r2: str
    field: int
    f_off: int
    f_end: int
    f_len: int


def _clamp(x: int, hi: int) -> int:
    return min(x, hi)


def contexts(row: str) -> list[Ctx]:
    """One context per position of `row`, the position itself masked."""
    n = len(row)
    delims = [i for i, c in enumerate(row) if not c.isalnum()]
    out = []
    for i in range(n):
        near = []
        for o in OFFSETS:
            j = i + o
            near.append(row[j] if 0 <= j < n else (BOS if j < 0 else EOS))
        # field coordinates with position i treated as alphanumeric
        k = bisect.bisect_left(delims, i)
        left = [d for d in delims[:k]]
        right = [d for d in delims[k:] if d != i]
        fstart = left[-1] + 1 if left else 0
        fend = right[0] if right else n
        out.append(Ctx(
            _clamp(i, POS_CLAMP), _clamp(n - 1 - i, POS_CLAMP),
            near[0], near[1], near[2], near[3],
            *(char_class(c) for c in near),
            _clamp(len(left), FIELD_CLAMP), _clamp(i - fstart, FIELD_CLAMP),
            _clamp(fend - 1 - i, FIELD_CLAMP), _clamp(fend - fstart, FIELD_CLAMP),
        ))
    return out


class Encoder:
    """One-hot encoding of `Ctx` over a fixed alphabet (the dataset's observed characters)."""

    def __init__(self, alphabet: Sequence[str]):
        self.alphabet = list(alphabet)
        self.index = {c: i for i, c in enumerate(self.alphabet)}
        chars = self.alphabet + [BOS, EOS]
        classes = list(CLASSES) + [BOS, EOS]
        names: list[tuple[str, object]] = []
        for f in ("l2", "l1", "r1", "r2"):
            names += [(f, c) for c in chars]
        for f in ("k_l2", "k_l1", "k_r1", "k_r2"):
            names += [(f, c) for c in classes]
        names += [("start", v) for v in range(POS_CLAMP + 1)]
        names += [("end", v) for v in range(POS_CLAMP + 1)]
        for f in ("field", "f_off", "f_end", "f_len"):
            names += [(f, v) for v in range(FIELD_CLAMP + 1)]
        self.names = names
        self.feature_index = {n: i for i, n in enumerate(names)}
        self.n_features = len(names)

    @property
    def n_classes(self) -> int:
        return len(self.alphabet)

    def active(self, ctx: Ctx) -> list[int]:
        fi = self.feature_index
        return [fi[(f, getattr(ctx, f))] for f in Ctx._fields if (f, getattr(ctx, f)) in fi]

    def matrix(self, ctxs: Sequence[Ctx]) -> np.ndarray:
        x = np.zeros((len(ctxs), self.n_features), np.uint32)
        for r, c in enumerate(ctxs):
            x[r, self.active(c)] = 1
        return x

    def targets(self, rows: Sequence[str]) -> np.ndarray:
        return np.array([self.index[c] for r in rows for c in r], np.uint32)


def examples(rows: Sequence[str]) -> tuple[list[Ctx], list[int]]:
    """Contexts of all positions of all rows, and the row length of each row (for splitting)."""
    ctxs: list[Ctx] = []
    lens = []
    for r in rows:
        ctxs.extend(contexts(r))
        lens.append(len(r))
    return ctxs, lens


def split_by_row(values: np.ndarray, lens: Sequence[int]) -> list[np.ndarray]:
    bounds = np.cumsum([0, *lens])
    return [values[bounds[i]:bounds[i + 1]] for i in range(len(lens))]
