"""V3: Convolutional coalesced Tsetlin Machine over the whole row (docs/VARIANT_STUDY.md).

Each example is the full row as a 1-D image of width W (longest training row + 8, right-padded),
one cell per character. Channels per cell: character one-hot, class one-hot, pad bit, is-target
bit; the target cell's character and class channels are zero, so the target is never read.
Clauses slide over windows of w cells (`patch_dim = (w, 1)`); TMU appends the window's
position as thermometer-coded literals. Unlike V1, a clause can match anywhere in the row, so it
can use evidence far from the target (for example the row's other delimiters).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .features import CLASSES, char_class
from .scorers import Scorer, register
from .tm_coalesced import model_size, train_cotm

CHUNK = 2000


class Convolutional(Scorer):
    kind = "sums"

    def fit(self, rows: Sequence[str]) -> Convolutional:
        self.W = max(len(r) for r in rows) + 8
        self.ch = self.enc.n_classes + len(CLASSES) + 2
        self.T = self.params["clauses"] // 5
        x = self._images(rows)
        y = self.enc.targets(rows)
        self.tm = train_cotm(x, y, self.enc.n_classes, self.params,
                             patch_dim=(self.params["window"], 1))
        self.size = model_size(self.tm)
        return self

    def _images(self, rows: Sequence[str]) -> np.ndarray:
        n = sum(len(r) for r in rows)
        A = self.enc.n_classes
        x = np.zeros((n, self.W, 1, self.ch), np.uint32)
        k = 0
        for r in rows:
            base = np.zeros((self.W, self.ch), np.uint32)
            for j, c in enumerate(r[: self.W]):
                base[j, self.enc.index[c]] = 1
                base[j, A + CLASSES.index(char_class(c))] = 1
            base[len(r):, A + len(CLASSES)] = 1
            for i in range(len(r)):
                img = base.copy()
                if i < self.W:
                    img[i, : A + len(CLASSES)] = 0
                    img[i, -1] = 1
                x[k, :, 0, :] = img
                k += 1
        return x

    def raw_ctxs(self, rows: Sequence[str]) -> np.ndarray:
        out = []
        for i in range(0, len(rows), 64):
            x = self._images(rows[i:i + 64])
            for j in range(0, len(x), CHUNK):
                _, cs = self.tm.predict(x[j:j + CHUNK], return_class_sums=True)
                out.append(np.asarray(cs, dtype=float))
        return np.vstack(out) if out else np.zeros((0, self.enc.n_classes))

    def raw(self, rows: Sequence[str]) -> list[np.ndarray]:
        flat = self.raw_ctxs(rows)
        bounds = np.cumsum([0, *(len(r) for r in rows)])
        return [flat[bounds[i]:bounds[i + 1]] for i in range(len(rows))]


register("ctm", Convolutional, [
    {"clauses": c, "window": w, "maxlit": 16, "seed": 1} for c in (500, 2000) for w in (3, 5)
])
