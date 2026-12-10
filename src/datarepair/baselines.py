"""Phase 1 baselines. Every method sees only the input rows (see `runner.Method`).

All parameters are fixed a-priori defaults, not tuned on any scored data:

- MIN_SUPPORT: a character class is accepted at a position if at least this fraction of the
  rows carry it there. 5% keeps the legitimate ISBN check digit `X` (9% of clean rows) and
  rejects an injected symbol that lands on a given position in only a few rows.
- NGRAM_ORDER, NGRAM_K, NGRAM_TAU: character n-gram order, add-k smoothing, and the
  probability below which a character is flagged as suspect.

Methods 2-4 assume fixed-width formats (date, time, isbn). Method 5 makes no width assumption.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from .api import Repair
from .metrics import edit_distance

MIN_SUPPORT = 0.05
NGRAM_ORDER = 3
NGRAM_K = 0.1
NGRAM_TAU = 0.02
_BOS, _EOS = "\x02", "\x03"


def _cls(c: str) -> str:
    """Character class: all digits are one class, every other character is its own class."""
    return "d" if c.isdigit() else c


@dataclass(frozen=True)
class Slot:
    accepted: frozenset[str]  # accepted character classes at this position
    fill: str  # replacement character: modal character among rows carrying an accepted class


@dataclass(frozen=True)
class Template:
    slots: tuple[Slot, ...]

    def conforms(self, row: str) -> bool:
        return len(row) == len(self.slots) and all(
            _cls(c) in s.accepted for c, s in zip(row, self.slots)
        )


def learn_template(rows: Sequence[str], min_support: float = MIN_SUPPORT) -> Template:
    """Position-wise consensus over the rows of the modal length."""
    width = Counter(len(r) for r in rows).most_common(1)[0][0]
    pool = [r for r in rows if len(r) == width]
    slots = []
    for i in range(width):
        chars = Counter(r[i] for r in pool)
        classes = Counter()
        for ch, n in chars.items():
            classes[_cls(ch)] += n
        accepted = frozenset(c for c, n in classes.items() if n / len(pool) >= min_support)
        fill = max(
            (ch for ch in chars if _cls(ch) in accepted),
            key=lambda ch: (chars[ch], ch),
            default=chars.most_common(1)[0][0],
        )
        slots.append(Slot(accepted, fill))
    return Template(tuple(slots))


def position_consensus(rows: Sequence[str]) -> Repair:
    """Baseline 2. Replace any character whose class is not supported at its position with the
    position's modal character; truncate or pad to the modal width. No alignment, so an
    insertion or deletion shifts every later character."""
    t = learn_template(rows)
    w = len(t.slots)
    out, flagged, suspects = [], [], []
    for row in rows:
        sus = {i for i, c in enumerate(row[:w]) if _cls(c) not in t.slots[i].accepted}
        sus |= set(range(w, len(row)))
        if len(row) < w:
            sus.add(max(len(row) - 1, 0))
        flagged.append(not t.conforms(row))
        suspects.append(sus if flagged[-1] else set())
        if not flagged[-1]:
            out.append(row)
            continue
        chars = [
            c if i < len(row) and _cls(c) in s.accepted else s.fill
            for i, (c, s) in enumerate(zip(row.ljust(w), t.slots))
        ]
        out.append("".join(chars))
    return Repair(out, flagged, suspects)


def _align(row: str, t: Template) -> tuple[str, set[int]]:
    """Minimum-cost alignment of `row` to the template (unit cost for substitution, insertion,
    deletion). Returns the repaired string and the suspect positions in `row`."""
    n, m = len(row), len(t.slots)
    inf = n + m + 1
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            if i and j:
                sub = 0 if _cls(row[i - 1]) in t.slots[j - 1].accepted else 1
                cost[i][j] = min(cost[i][j], cost[i - 1][j - 1] + sub)
            if i:
                cost[i][j] = min(cost[i][j], cost[i - 1][j] + 1)
            if j:
                cost[i][j] = min(cost[i][j], cost[i][j - 1] + 1)
    out: list[str] = []
    sus: set[int] = set()
    i, j = n, m
    while i or j:
        if i and j:
            ok = _cls(row[i - 1]) in t.slots[j - 1].accepted
            if cost[i][j] == cost[i - 1][j - 1] + (0 if ok else 1):
                out.append(row[i - 1] if ok else t.slots[j - 1].fill)
                if not ok:
                    sus.add(i - 1)
                i, j = i - 1, j - 1
                continue
        if i and cost[i][j] == cost[i - 1][j] + 1:  # extra character in the row
            sus.add(i - 1)
            i -= 1
        else:  # character missing from the row
            out.append(t.slots[j - 1].fill)
            sus.add(min(i, n - 1))
            j -= 1
    return "".join(reversed(out)), sus


def shape_template(rows: Sequence[str]) -> Repair:
    """Baseline 3. Learn the per-position template, flag rows that do not conform, and repair
    flagged rows by minimum-cost alignment to it. Handles insertion, deletion and substitution."""
    t = learn_template(rows)
    out, flagged, suspects = [], [], []
    for row in rows:
        if t.conforms(row):
            out.append(row)
            flagged.append(False)
            suspects.append(set())
        else:
            rep, sus = _align(row, t)
            out.append(rep)
            flagged.append(True)
            suspects.append(sus)
    return Repair(out, flagged, suspects)


def nearest_neighbour(rows: Sequence[str]) -> Repair:
    """Baseline 4. Rows that conform to the template are taken as likely clean. Each
    non-conforming row is replaced by its nearest likely-clean row by edit distance (ties go
    to the lexicographically smallest). Replacing a whole row rarely recovers the original,
    so this is expected to be weak on exact match: it measures how far detection alone gets."""
    t = learn_template(rows)
    clean = sorted({r for r in rows if t.conforms(r)})
    out, flagged = [], []
    for row in rows:
        if t.conforms(row) or not clean:
            out.append(row)
            flagged.append(False)
        else:
            out.append(min(clean, key=lambda c: (edit_distance(row, c), c)))
            flagged.append(True)
    return Repair(out, flagged)


class _CharLM:
    """Add-k smoothed character n-gram model over left context, trained on the input rows.

    `exclude(row)` / `include(row)` remove and restore one row's own n-gram counts, so a row
    can be scored leave-one-out. The vocabulary (a smoothing constant) is kept from all rows.
    """

    def __init__(self, rows: Sequence[str], order: int, k: float):
        self.order, self.k = order, k
        self.counts: dict[str, Counter] = {}
        vocab = {_EOS}
        for r in rows:
            vocab.update(r)
            self._add(r, 1)
        self.vocab = sorted(vocab)

    def _grams(self, row: str):
        s = _BOS * (self.order - 1) + row + _EOS
        for i in range(self.order - 1, len(s)):
            yield s[i - self.order + 1 : i], s[i]

    def _add(self, row: str, sign: int) -> None:
        for ctx, ch in self._grams(row):
            self.counts.setdefault(ctx, Counter())[ch] += sign

    def exclude(self, row: str) -> None:
        self._add(row, -1)

    def include(self, row: str) -> None:
        self._add(row, 1)

    def prob(self, ctx: str, ch: str) -> float:
        c = self.counts.get(ctx, Counter())
        return (c[ch] + self.k) / (sum(c.values()) + self.k * len(self.vocab))

    def best(self, ctx: str) -> str:
        return max(self.vocab, key=lambda ch: (self.prob(ctx, ch), ch))


def ngram_lm(rows: Sequence[str]) -> Repair:
    """Baseline 5. Character n-gram model trained on the (corrupted) rows and applied
    leave-one-out: each row is scored and repaired with its own n-grams removed from the
    counts, so its own corruption cannot vouch for itself (the masked predictors are
    out-of-fold for the same reason). A character is suspect if its probability given the
    preceding characters is below NGRAM_TAU. Suspect characters are replaced by the most
    probable one given the already-repaired prefix. If the most probable symbol is
    end-of-string the row is truncated there."""
    return _ngram(rows, leave_one_out=True)


def ngram_lm_insample(rows: Sequence[str]) -> Repair:
    """Variant of baseline 5 scored in-sample (each row counts its own n-grams). Kept only to
    document the effect of leave-one-out scoring; superseded as a baseline by `ngram_lm`."""
    return _ngram(rows, leave_one_out=False)


def _ngram(rows: Sequence[str], leave_one_out: bool) -> Repair:
    lm = _CharLM(rows, NGRAM_ORDER, NGRAM_K)
    pad = NGRAM_ORDER - 1
    out, flagged, suspects = [], [], []
    for row in rows:
        if leave_one_out:
            lm.exclude(row)
        prefix = _BOS * pad
        rep: list[str] = []
        sus: set[int] = set()
        for i, c in enumerate(row):
            ctx = prefix[len(prefix) - pad :]
            if lm.prob(ctx, c) < NGRAM_TAU:
                sus.add(i)
                c = lm.best(ctx)
                if c == _EOS:
                    sus.update(range(i, len(row)))
                    break
            rep.append(c)
            prefix += c
        if leave_one_out:
            lm.include(row)
        out.append("".join(rep))
        flagged.append(bool(sus))
        suspects.append(sus)
    return Repair(out, flagged, suspects)


__all__ = [
    "learn_template",
    "nearest_neighbour",
    "ngram_lm",
    "position_consensus",
    "shape_template",
]


# ---- Baseline 6: classical masked-position predictor (scikit-learn) ----

MASK_TAU = 0.02  # a character is suspect if its out-of-fold predicted probability is below this
MASK_FOLDS = 5
MASK_SEED = 1
_PAD = "\x00"


def _masked_predictor(rows: Sequence[str], make_model, tau: float = MASK_TAU) -> Repair:
    """Mask each position in turn and predict its character from the other positions.

    Features are one-hot characters at all other positions. Predictions are out-of-fold
    (5-fold, fixed seed): a row never helps predict itself, otherwise the model would simply
    memorise the corrupted character. A character is suspect if the model gives it probability
    below MASK_TAU, and is replaced by the most probable character. Rows are truncated or
    padded to the modal width without alignment, as in `position_consensus`.
    """
    import numpy as np
    from sklearn.model_selection import KFold
    from sklearn.preprocessing import OneHotEncoder

    w = Counter(len(r) for r in rows).most_common(1)[0][0]
    grid = [list(r[:w].ljust(w, _PAD)) for r in rows]
    n = len(rows)
    folds = list(KFold(MASK_FOLDS, shuffle=True, random_state=MASK_SEED).split(range(n)))
    best = [[""] * w for _ in range(n)]
    prob_obs = np.zeros((n, w))
    for pos in range(w):
        cols = [j for j in range(w) if j != pos]
        x = np.array([[g[j] for j in cols] for g in grid], dtype=object)
        y = np.array([g[pos] for g in grid])
        xe = OneHotEncoder(handle_unknown="ignore", sparse_output=False).fit_transform(x)
        for tr, te in folds:
            classes = np.unique(y[tr])
            if len(classes) == 1:
                proba, cls = np.ones((len(te), 1)), classes
            else:
                model = make_model().fit(xe[tr], y[tr])
                proba, cls = model.predict_proba(xe[te]), model.classes_
            index = {c: k for k, c in enumerate(cls)}
            for r, row in zip(te, proba):
                best[r][pos] = str(cls[int(np.argmax(row))])
                prob_obs[r, pos] = row[index[y[r]]] if y[r] in index else 0.0
    out, flagged, suspects = [], [], []
    for i, row in enumerate(rows):
        sus = {p for p in range(min(len(row), w)) if prob_obs[i, p] < tau}
        sus |= set(range(w, len(row)))
        if len(row) < w:
            sus |= {min(p, max(len(row) - 1, 0)) for p in range(len(row), w)}
        chars = [best[i][p] if prob_obs[i, p] < tau else grid[i][p] for p in range(w)]
        out.append("".join(c for c in chars if c != _PAD))
        flagged.append(bool(sus))
        suspects.append(sus)
    return Repair(out, flagged, suspects)


def masked_lr(rows: Sequence[str], tau: float = MASK_TAU) -> Repair:
    """Baseline 6a: masked-position predictor with multinomial logistic regression."""
    from sklearn.linear_model import LogisticRegression

    return _masked_predictor(rows, lambda: LogisticRegression(max_iter=300), tau)


def masked_rf(rows: Sequence[str], tau: float = MASK_TAU) -> Repair:
    """Baseline 6b: masked-position predictor with a random forest."""
    from sklearn.ensemble import RandomForestClassifier

    return _masked_predictor(
        rows,
        lambda: RandomForestClassifier(n_estimators=50, random_state=MASK_SEED, n_jobs=1),
        tau,
    )


__all__ += ["masked_lr", "masked_rf", "ngram_lm_insample"]
