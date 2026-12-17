"""Scorers for masked exact-character prediction (docs/VARIANT_STUDY.md).

A scorer is built for one dataset's alphabet, trained on rows (`fit`), and returns raw scores per
position (`raw`), which `log_proba` turns into normalised log-probabilities over the alphabet.
Counting scorers return log-probabilities as raw scores; TM scorers return class sums, and the
probability head (softmax temperature or Helin's score) is a separate, post-hoc choice.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

import numpy as np

from .features import Ctx, Encoder, contexts, examples, split_by_row

FLOOR = 1e-6
KAPPAS = (0.05, 0.1, 0.25, 0.5, 1.0)
# Fresh-format test only (docs/FRESH_FORMAT_STUDY.md): two more softmax temperatures.
FRESH_KAPPAS = KAPPAS + (2.0, 4.0)


def normalise(p: np.ndarray) -> np.ndarray:
    p = np.maximum(p, FLOOR)
    return np.log(p / p.sum(axis=1, keepdims=True))


def log_softmax(v: np.ndarray, scale: float) -> np.ndarray:
    z = v / scale
    z = z - z.max(axis=1, keepdims=True)
    return z - np.log(np.exp(z).sum(axis=1, keepdims=True))


class Scorer:
    """Base class. Subclasses implement `_fit(ctxs, y)` and `_raw(ctxs)`."""

    kind = "logp"  # "logp": raw scores are log-probabilities; "sums": TM class sums

    def __init__(self, alphabet: Sequence[str], **params):
        self.enc = Encoder(alphabet)
        self.params = params

    def fit(self, rows: Sequence[str]) -> Scorer:
        ctxs, _ = examples(rows)
        self._fit(ctxs, self.enc.targets(rows))
        return self

    def raw(self, rows: Sequence[str]) -> list[np.ndarray]:
        ctxs, lens = examples(rows)
        if not ctxs:
            return [np.zeros((0, self.enc.n_classes)) for _ in rows]
        return split_by_row(self._raw(ctxs), lens)

    def raw_ctxs(self, rows: Sequence[str]) -> np.ndarray:
        """Raw scores for all positions of all rows, stacked."""
        ctxs, _ = examples(rows)
        return self._raw(ctxs)

    def _fit(self, ctxs: list[Ctx], y: np.ndarray) -> None:
        raise NotImplementedError

    def _raw(self, ctxs: list[Ctx]) -> np.ndarray:
        raise NotImplementedError


def heads(kind: str, T: float | None = None,
          kappas: Sequence[float] = KAPPAS) -> dict[str, callable]:
    """Probability heads applicable to a scorer's raw output, keyed by name."""
    if kind == "logp":
        return {"logp": lambda v: v}
    out = {f"softmax_k{k:g}": (lambda v, k=k: log_softmax(v, k * T))
           for k in kappas}
    out["helin"] = lambda v: normalise((1.0 + np.clip(v, -T, T) / T) / 2.0)
    return out


# ---------------------------------------------------------------- counting comparators


class Modal(Scorer):
    """P(char | position from start), add-alpha. The Phase 2 TM's information, exact chars."""

    def _fit(self, ctxs, y):
        a = self.params.get("alpha", 1.0)
        C = self.enc.n_classes
        self.counts = defaultdict(lambda: np.zeros(C))
        tot = np.zeros(C)
        for c, t in zip(ctxs, y):
            self.counts[c.start][t] += 1
            tot[t] += 1
        self.prior = (tot + a) / (tot.sum() + a * C)
        self.alpha = a

    def _raw(self, ctxs):
        C = self.enc.n_classes
        out = np.empty((len(ctxs), C))
        for i, c in enumerate(ctxs):
            n = self.counts.get(c.start)
            out[i] = self.prior if n is None else (n + self.alpha) / (n.sum() + self.alpha * C)
        return np.log(out)


LADDER = (
    lambda c: (c.start, c.end, c.l1, c.r1, c.l2, c.r2),
    lambda c: (c.start, c.end, c.l1, c.r1),
    lambda c: (c.field, c.f_off, c.l1, c.r1),
    lambda c: (c.start, c.l1),
    lambda c: (c.start,),
)


class WittenBell(Scorer):
    """Witten-Bell interpolated back-off over a fixed ladder of the shared features."""

    def _fit(self, ctxs, y):
        C = self.enc.n_classes
        self.tables = [defaultdict(lambda: np.zeros(C)) for _ in LADDER]
        tot = np.zeros(C)
        for c, t in zip(ctxs, y):
            for tab, key in zip(self.tables, LADDER):
                tab[key(c)][t] += 1
            tot[t] += 1
        self.base = (tot + 1) / (tot.sum() + C)
        self.tables = [dict(t) for t in self.tables]

    def _prob(self, c: Ctx) -> np.ndarray:
        p = self.base
        for tab, key in zip(reversed(self.tables), reversed(LADDER)):
            n = tab.get(key(c))
            if n is None:
                continue
            types = float((n > 0).sum())
            p = (n + types * p) / (n.sum() + types)
        return p

    def _raw(self, ctxs):
        cache: dict[Ctx, np.ndarray] = {}
        out = np.empty((len(ctxs), self.enc.n_classes))
        for i, c in enumerate(ctxs):
            p = cache.get(c)
            if p is None:
                p = cache[c] = self._prob(c)
            out[i] = p
        return np.log(out)


class LogReg(Scorer):
    """Multinomial logistic regression on the shared binary features."""

    def _fit(self, ctxs, y):
        from scipy.sparse import csr_matrix
        from sklearn.linear_model import LogisticRegression

        x = csr_matrix(self.enc.matrix(ctxs), dtype=np.float64)
        self.classes = np.unique(y)
        if len(self.classes) == 1:
            self.model = None
            return
        self.model = LogisticRegression(C=self.params.get("C", 1.0), max_iter=2000)
        self.model.fit(x, y)

    def _raw(self, ctxs):
        from scipy.sparse import csr_matrix

        p = np.full((len(ctxs), self.enc.n_classes), FLOOR)
        if self.model is None:
            p[:, self.classes[0]] = 1.0
        else:
            x = csr_matrix(self.enc.matrix(ctxs), dtype=np.float64)
            p[:, self.model.classes_] = self.model.predict_proba(x)
        return normalise(p)


SCORERS: dict[str, type[Scorer]] = {"modal": Modal, "wb_counter": WittenBell, "logreg": LogReg}

# Configuration grids (docs/VARIANT_STUDY.md). TM grids are registered by the variant modules.
GRIDS: dict[str, list[dict]] = {
    "modal": [{"alpha": 0.1}, {"alpha": 1.0}],
    "wb_counter": [{}],
    "logreg": [{"C": 0.1}, {"C": 1.0}, {"C": 10.0}],
}


def register(name: str, cls: type[Scorer], grid: list[dict]) -> None:
    SCORERS[name] = cls
    GRIDS[name] = grid


def config_name(params: dict) -> str:
    return "_".join(f"{k}{v:g}" if isinstance(v, (int, float)) else f"{k}{v}"
                    for k, v in sorted(params.items())) or "default"


__all__ = ["GRIDS", "SCORERS", "Scorer", "config_name", "contexts", "heads", "register"]
