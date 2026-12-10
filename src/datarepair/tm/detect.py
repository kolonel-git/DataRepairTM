"""Row and position flags from a masked-class TM with out-of-fold denoising rounds.

Procedure (docs/TM_DESIGN.md):
1. Encode every row (`encode.Encoder`).
2. Round r = 0..rounds-1: split rows into K interleaved folds; for each fold train on the other
   folds' kept rows and flag the held-out rows. A position is flagged when the observed class
   is not the TM's top class by a margin above `theta` (in units of T). Flagged rows are dropped
   from training in the next round, but at most `drop_cap` of the rows (the least suspicious
   flagged rows are kept back when the cap binds).
3. A final TM is trained on the rows kept after the last round and scores every row. Its flags
   are the reported flags, so the extracted rules describe one model; the last round's
   out-of-fold flags are returned for the self-vouching check.

The method only flags: rows are returned unchanged. It never sees ground truth.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np

from ..api import Repair
from .encode import Encoder
from .model import ClauseTable, TMParams, class_sums, train


@dataclass(frozen=True)
class TMConfig:
    clauses: int = 40
    T: int = 20
    s: float = 3.0
    theta: float = 0.0
    rounds: int = 2
    # Fixed before any dev-fold run (D-041); not part of the grid.
    epochs: int = 30
    K: int = 5
    drop_cap: float = 0.5
    min_count: int = 2
    seed: int = 1

    @property
    def params(self) -> TMParams:
        return TMParams(self.clauses, self.T, self.s, self.epochs)

    @property
    def size(self) -> int:
        """Model size for the selection tie-break."""
        return self.clauses


@dataclass
class TMResult:
    repair: Repair
    final_flags: np.ndarray
    oof_flags: np.ndarray
    encoder: Encoder
    table: ClauseTable
    x: np.ndarray  # all examples, stacked
    y: np.ndarray
    owner: np.ndarray  # row index of each example
    kept: np.ndarray  # rows used to train the final model
    extra: dict = field(default_factory=dict)


def position_margins(cs: np.ndarray, y: np.ndarray, T: int) -> np.ndarray:
    """(top class sum - observed class sum) / T; 0 when the observed class is on top."""
    return (cs.max(axis=1) - cs[np.arange(len(y)), y]) / T


def position_flags(cs: np.ndarray, y: np.ndarray, T: int, theta: float) -> np.ndarray:
    """Argmax rule: the observed class is not the top class, by a margin above theta."""
    return (np.argmax(cs, axis=1) != y) & (position_margins(cs, y, T) > theta)


def _per_row(values: np.ndarray, owner: np.ndarray, n: int, reduce: Callable) -> np.ndarray:
    out = np.zeros(n, dtype=values.dtype)
    reduce.at(out, owner, values)
    return out


def _stack(ex, idx):
    return (np.vstack([ex[i][0] for i in idx]), np.concatenate([ex[i][1] for i in idx]))


def _cap(flag: np.ndarray, score: np.ndarray, cap: float) -> np.ndarray:
    """Rows to keep for training: unflagged rows, plus the least suspicious flagged rows when
    more than `cap` of all rows are flagged."""
    keep = ~flag
    n_keep_min = int(np.ceil((1 - cap) * len(flag)))
    if keep.sum() < n_keep_min:
        flagged = np.flatnonzero(flag)
        order = flagged[np.argsort(score[flagged], kind="stable")]
        keep[order[: n_keep_min - keep.sum()]] = True
    return keep


def detect(rows: Sequence[str], cfg: TMConfig = TMConfig()) -> TMResult:
    n = len(rows)
    if n < cfg.K:
        raise ValueError(f"need at least K={cfg.K} rows, got {n}")
    enc = Encoder(cfg.min_count).fit(rows)
    nt = enc.n_targets
    ex = [enc.examples(r) for r in rows]
    folds = [np.arange(f, n, cfg.K) for f in range(cfg.K)]
    keep = np.ones(n, bool)
    oof = np.zeros(n, bool)
    for rnd in range(cfg.rounds):
        oof = np.zeros(n, bool)
        score = np.zeros(n)
        for f, test in enumerate(folds):
            train_idx = [i for i in range(n) if i % cfg.K != f and keep[i]]
            tm = train(*_stack(ex, train_idx), nt, cfg.params, cfg.seed + 100 * rnd + f)
            xt, yt = _stack(ex, test)
            own = np.concatenate([[j] * len(ex[i][1]) for j, i in enumerate(test)])
            cs = class_sums(tm, xt)
            pf = position_flags(cs, yt, cfg.T, cfg.theta)
            oof[test] = _per_row(pf, own, len(test), np.logical_or)
            score[test] = _per_row(position_margins(cs, yt, cfg.T), own, len(test), np.maximum)
        keep = _cap(oof, score, cfg.drop_cap)

    kept = np.flatnonzero(keep)
    tm = train(*_stack(ex, kept), nt, cfg.params, cfg.seed + 999)
    x, y = _stack(ex, range(n))
    owner = np.concatenate([[i] * len(e[1]) for i, e in enumerate(ex)])
    cs = class_sums(tm, x)
    pf = position_flags(cs, y, cfg.T, cfg.theta)
    final = _per_row(pf, owner, n, np.logical_or)
    suspects = [set() for _ in range(n)]
    for pos_idx in np.flatnonzero(pf):
        i = owner[pos_idx]
        first = np.searchsorted(owner, i)
        p = int(pos_idx - first)
        if rows[i]:
            suspects[i].add(min(p, len(rows[i]) - 1))  # END position maps to the last char
    repair = Repair(list(rows), [bool(f) for f in final], suspects)
    table = ClauseTable.from_tm(tm, nt, cfg.T)
    return TMResult(repair, final, oof, enc, table, x, y, owner, keep,
                    {"class_sums": cs})


def tm_method(cfg: TMConfig = TMConfig()) -> Callable[[Sequence[str]], Repair]:
    """A `rows -> Repair` method for the runner."""
    def method(rows: Sequence[str]) -> Repair:
        return detect(rows, cfg).repair
    method.__name__ = f"tm_detect_{cfg.clauses}_{cfg.T}_{cfg.s}_{cfg.theta}_{cfg.rounds}"
    return method
