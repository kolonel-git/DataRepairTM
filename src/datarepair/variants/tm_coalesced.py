"""V1: Coalesced Tsetlin Machine (shared clause pool) as a masked exact-character scorer.

`TMCoalescedClassifier` with focused negative sampling and weighted clauses, trained on the shared
context features. Raw output: unclipped class sums; probability heads in `scorers.heads`
(softmax with temperature kappa * T for V1, Helin's score for V2).
"""

from __future__ import annotations

import logging

import numpy as np

for _name in ("tmu.clause_bank.clause_bank_cuda", "tmu.util.cuda_profiler"):
    logging.getLogger(_name).disabled = True

from tmu.models.classification.coalesced_classifier import TMCoalescedClassifier

from .scorers import Scorer, register


class FixedCoTM(TMCoalescedClassifier):
    """TMU sizes the weight banks from max(y) + 1; fix the class count instead."""

    def __init__(self, n_classes: int, *args, **kwargs):
        self._n_classes = n_classes
        super().__init__(*args, **kwargs)

    def init_weight_bank(self, X, Y):
        super().init_weight_bank(X, np.append(Y, self._n_classes - 1))


def train_cotm(x, y, n_classes: int, p: dict, **extra) -> FixedCoTM:
    tm = FixedCoTM(
        n_classes, p["clauses"], p["clauses"] // 5, p.get("s", 5.0),
        focused_negative_sampling=True, weighted_clauses=True,
        max_included_literals=p.get("maxlit"), platform="CPU", seed=p.get("seed", 1), **extra,
    )
    for _ in range(p.get("epochs", 15)):
        tm.fit(x, y)
    return tm


class ClausePool:
    """Exact, vectorised class sums of a trained coalesced TM (TMU predicts one example at a time
    in Python). A clause fires when none of its included literals is 0; clauses with no included
    literal output 0 at prediction time, as in TMU. Checked against `predict` in the tests."""

    def __init__(self, tm: TMCoalescedClassifier, n_features: int):
        inc = np.asarray(tm.clause_bank.get_literals()).astype(bool)[:, : 2 * n_features]
        self.pos = inc[:, :n_features].T.astype(np.float32)
        self.neg = inc[:, n_features:].T.astype(np.float32)
        self.nonempty = inc.any(axis=1)
        self.w = np.vstack([np.asarray(tm.weight_banks[c].get_weights())
                            for c in range(tm.number_of_classes)]).T.astype(np.float32)

    def sums(self, x: np.ndarray, chunk: int = 20000) -> np.ndarray:
        out = []
        for i in range(0, len(x), chunk):
            xb = x[i:i + chunk].astype(np.float32)
            viol = (1.0 - xb) @ self.pos + xb @ self.neg
            fire = (viol < 0.5) & self.nonempty
            out.append(fire.astype(np.float32) @ self.w)
        return np.vstack(out).astype(float) if out else np.zeros((0, self.w.shape[1]))


def model_size(tm: TMCoalescedClassifier) -> int:
    """Included literals summed over clauses that carry a non-zero weight for some class."""
    lits = np.asarray(tm.clause_bank.get_literals()).astype(bool)
    w = np.vstack([np.asarray(tm.weight_banks[c].get_weights())
                   for c in range(tm.number_of_classes)])
    return int(lits[(w != 0).any(axis=0)].sum())


class Coalesced(Scorer):
    kind = "sums"

    def _fit(self, ctxs, y):
        self.T = self.params["clauses"] // 5
        self.tm = train_cotm(self.enc.matrix(ctxs), y, self.enc.n_classes, self.params)
        self.size = model_size(self.tm)
        self.pool = ClausePool(self.tm, self.enc.n_features)

    def _raw(self, ctxs):
        return self.pool.sums(self.enc.matrix(ctxs))


register("cotm", Coalesced, [
    {"clauses": c, "maxlit": m, "seed": 1} for c in (500, 2000) for m in (2, 4, 8, 32)
])

# Exploratory, post hoc (VARIANT_STUDY deviation 9): the selected V1 configuration trained four
# times longer. Not part of any selection or gate.
register("cotm_e60", Coalesced, [{"clauses": 2000, "maxlit": 32, "seed": 1, "epochs": 60}])
