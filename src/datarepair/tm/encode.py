"""Positional examples for the masked-class TM.

Each row `r` yields one example per position of `r + END`. Features: a one-hot of the position
counted from the start (positions 0..W+1 for modal width W, later positions clamped to the last
bucket). Target: the character class at that position (`d` for any digit, every other character
its own class, `?` for classes seen fewer than `min_count` times, `END` after the last character).

No feature reveals where the row ends (no position-from-end, no right context), so a length
change surfaces as a class mismatch: an extra character sits where END is expected, a missing
one puts END where a character is expected.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

import numpy as np

END = "END"
RARE = "?"


def class_of(ch: str) -> str:
    return "d" if ch.isdigit() else ch


class Encoder:
    def __init__(self, min_count: int = 2):
        self.min_count = min_count

    def fit(self, rows: Sequence[str]) -> Encoder:
        if not rows:
            raise ValueError("no rows")
        width = Counter(len(r) for r in rows).most_common(1)[0][0]
        self.n_pos = width + 2
        counts = Counter(class_of(c) for r in rows for c in r)
        self.targets: list[str] = sorted(c for c, n in counts.items() if n >= self.min_count)
        self.targets += [RARE, END]
        self._index = {t: i for i, t in enumerate(self.targets)}
        self.feature_names = [f"pos={i}" for i in range(self.n_pos)]
        return self

    @property
    def n_targets(self) -> int:
        return len(self.targets)

    def target(self, cls: str) -> int:
        return self._index.get(cls, self._index[RARE])

    def examples(self, row: str) -> tuple[np.ndarray, np.ndarray]:
        """(X uint32 of shape (len(row) + 1, n_pos), y uint32 of shape (len(row) + 1,))."""
        n = len(row) + 1
        x = np.zeros((n, self.n_pos), np.uint32)
        x[np.arange(n), np.minimum(np.arange(n), self.n_pos - 1)] = 1
        y = [self.target(class_of(c)) for c in row] + [self._index[END]]
        return x, np.asarray(y, np.uint32)
