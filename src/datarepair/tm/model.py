"""TMU wrapper with a fixed class list, and clause tables for exact class-sum recomputation."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

for _name in ("tmu.clause_bank.clause_bank_cuda", "tmu.util.cuda_profiler"):
    logging.getLogger(_name).disabled = True  # CUDA-missing warnings on CPU-only machines

from tmu.models.classification.vanilla_classifier import TMClassifier


class _FixedClassTM(TMClassifier):
    """TMU infers the class count from max(y) + 1, so a training set that lacks the highest
    class index would build a smaller model. Fixing the count keeps indices stable."""

    def __init__(self, n_classes: int, *args, **kwargs):
        self._n_classes = n_classes
        super().__init__(*args, **kwargs)

    def init_num_classes(self, X: np.ndarray, Y: np.ndarray) -> int:
        return self._n_classes


@dataclass(frozen=True)
class TMParams:
    clauses: int = 40
    T: int = 20
    s: float = 3.0
    epochs: int = 30


def train(x: np.ndarray, y: np.ndarray, n_classes: int, p: TMParams, seed: int) -> _FixedClassTM:
    if seed < 1:
        raise ValueError("TMU seed must be >= 1")
    tm = _FixedClassTM(n_classes, p.clauses, p.T, p.s, platform="CPU", weighted_clauses=True,
                       seed=seed)
    for _ in range(p.epochs):
        tm.fit(x, y)
    return tm


def class_sums(tm: _FixedClassTM, x: np.ndarray) -> np.ndarray:
    _, cs = tm.predict(x, return_class_sums=True)
    return np.asarray(cs, dtype=float)


@dataclass(frozen=True)
class ClauseTable:
    """All clauses of a trained TM. include[c, j]: literal j is in clause c, where literals
    0..F-1 are the features and F..2F-1 their negations. weight[c] is signed; cls[c] is the
    class whose sum the clause votes in."""

    include: np.ndarray
    weight: np.ndarray
    cls: np.ndarray
    n_classes: int
    T: int

    @classmethod
    def from_tm(cls, tm: _FixedClassTM, n_classes: int, T: int) -> ClauseTable:
        inc, w, k = [], [], []
        for c in range(n_classes):
            inc.append(np.asarray(tm.clause_banks[c].get_literals()).astype(bool))
            ww = np.asarray(tm.weight_banks[c].get_weights())
            w.append(ww)
            k.append(np.full(len(ww), c))
        return cls(np.vstack(inc), np.concatenate(w), np.concatenate(k), n_classes, T)

    @property
    def active(self) -> np.ndarray:
        """Clauses that can vote: at least one literal and a non-zero weight. (Empty clauses
        output 0 at prediction time in TMU.)"""
        return self.include.any(axis=1) & (self.weight != 0)

    def sums(self, x: np.ndarray, keep: np.ndarray | None = None) -> np.ndarray:
        """Class sums recomputed from the clauses, unclipped like TMU's `predict` default;
        `keep` restricts voting to a subset of clauses."""
        lit = np.hstack([x, 1 - x]).astype(bool)
        violated = (~lit[:, None, :] & self.include[None, :, :]).any(axis=2)
        fire = ~violated & self.active[None, :]
        if keep is not None:
            fire &= keep[None, :]
        out = np.zeros((len(x), self.n_classes))
        for c in range(self.n_classes):
            m = self.cls == c
            out[:, c] = (fire[:, m] * self.weight[m]).sum(axis=1)
        return out
