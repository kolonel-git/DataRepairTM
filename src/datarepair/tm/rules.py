"""Readable rules from a trained TM and their faithfulness (ROADMAP Phase 2, D-041).

The full clause set reproduces the TM's class sums exactly, so faithfulness is measured on a
reduced set R_k: the top-k active clauses per class by |weight|. k is the smallest value in
K_STEPS whose row flags agree with the final TM's on >= 0.95 of rows AND reproduce >= 0.95 of its
flagged rows. Agreement alone is dominated by clean rows; reproduction alone is passed by a set
that flags everything; both are required.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .detect import TMResult, _per_row, position_flags

K_STEPS = (1, 2, 4, 8, 16)
TARGET = 0.95


def top_k(res: TMResult, k: int) -> np.ndarray:
    """Mask of the top-k active clauses per class by |weight| (stable order on ties)."""
    t = res.table
    sel = np.zeros(len(t.weight), bool)
    for c in range(t.n_classes):
        ids = np.flatnonzero((t.cls == c) & t.active)
        ids = ids[np.argsort(-np.abs(t.weight[ids]), kind="stable")][:k]
        sel[ids] = True
    return sel


def row_flags(res: TMResult, keep: np.ndarray | None, theta: float) -> np.ndarray:
    cs = res.table.sums(res.x, keep)
    pf = position_flags(cs, res.y, res.table.T, theta)
    return _per_row(pf, res.owner, len(res.final_flags), np.logical_or)


@dataclass(frozen=True)
class Faithfulness:
    k: int | None  # smallest passing k; None if no step passes
    agreement: float  # at the chosen k (or the largest step if none passes)
    reproduction: float
    n_rules: int
    literals_mean: float
    full_set_exact: bool  # recomputed class sums equal TMU's


def faithfulness(res: TMResult, theta: float) -> Faithfulness:
    final = res.final_flags
    full_exact = bool(np.array_equal(res.table.sums(res.x), res.extra["class_sums"]))
    for k in K_STEPS:
        sel = top_k(res, k)
        red = row_flags(res, sel, theta)
        agree = float((red == final).mean())
        repro = float((red & final).sum() / final.sum()) if final.any() else 1.0
        if (agree >= TARGET and repro >= TARGET) or k == K_STEPS[-1]:
            passed = agree >= TARGET and repro >= TARGET
            lits = res.table.include[sel].sum(axis=1)
            return Faithfulness(k if passed else None, agree, repro, int(sel.sum()),
                                float(lits.mean()) if sel.any() else 0.0, full_exact)
    raise AssertionError("unreachable")


def render(res: TMResult, keep: np.ndarray) -> list[str]:
    """Rules as text. Features are a one-hot of the position, so a clause is equivalent to a
    position set: one positive literal fixes the position; negated literals exclude positions.
    The rewrite is lossless given the one-hot encoding."""
    t, enc = res.table, res.encoder
    n_feat = len(enc.feature_names)
    out = []
    for c in np.flatnonzero(keep):
        inc = t.include[c]
        pos = [int(j) for j in np.flatnonzero(inc[:n_feat])]
        neg = [int(j) for j in np.flatnonzero(inc[n_feat:])]
        if len(pos) > 1:
            cond = "never (two positions required)"
        elif pos:
            last = enc.n_pos - 1  # the last bucket holds every position from `last` on
            cond = f"pos >= {last}" if pos[0] == last else f"pos == {pos[0]}"
        else:
            cond = "pos not in {" + ", ".join(map(str, neg)) + "}"
        if pos and pos[0] in neg:
            cond = "never (position both required and excluded)"
        sign = "+" if t.weight[c] > 0 else "-"
        out.append(f"{sign}{abs(int(t.weight[c]))} for class {enc.targets[t.cls[c]]!r} "
                   f"if {cond}")
    return out
