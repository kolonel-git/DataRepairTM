"""Shared repair search with abstention (docs/VARIANT_STUDY.md). Only the scorer differs.

Row score: sum over positions of log p(char | context) - log q(char), q the add-one unigram of the
training rows. Greedy search, up to MAX_STEPS edits; at each step the candidates are single
edits at the N_POS lowest-scoring positions and at the row end. The full path is recorded with
each step's gain, so the output for any abstention margin delta is read off without re-running.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence

import numpy as np

from .scorers import Scorer

MAX_STEPS = 4
N_POS = 3
DELTAS = (0.0, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0)


def unigram_logq(rows: Sequence[str], alphabet: Sequence[str]) -> np.ndarray:
    n = Counter(c for r in rows for c in r)
    v = np.array([n[c] + 1.0 for c in alphabet])
    return np.log(v / v.sum())


def candidates(row: str, contrib: np.ndarray, alphabet: Sequence[str]) -> list[str]:
    """Single edits at the N_POS lowest-scoring positions and at the end of the row."""
    sites = list(np.argsort(contrib, kind="stable")[:N_POS]) if len(row) else []
    out: set[str] = set()
    for p in sites:
        p = int(p)
        if len(row) > 1:
            out.add(row[:p] + row[p + 1:])
        for a in alphabet:
            if a != row[p]:
                out.add(row[:p] + a + row[p + 1:])
            out.add(row[:p] + a + row[p:])
            out.add(row[:p + 1] + a + row[p + 1:])
    for a in alphabet:
        out.add(row + a)
    out.discard(row)
    return sorted(out)


def search(
    rows: Sequence[str],
    scorer: Scorer,
    head: Callable[[np.ndarray], np.ndarray],
    logq: np.ndarray,
    max_steps: int = MAX_STEPS,
) -> list[list[tuple[str, float]]]:
    """Greedy path per row: [(row after step, gain of the step), ...], gains > 0 only."""
    alphabet = scorer.enc.alphabet
    index = scorer.enc.index
    paths: list[list[tuple[str, float]]] = [[] for _ in rows]
    current = list(rows)
    active = list(range(len(rows)))

    def score(strings: list[str]) -> tuple[np.ndarray, list[np.ndarray]]:
        logp = head(scorer.raw_ctxs(strings)) if strings else np.zeros((0, len(alphabet)))
        tot, contribs, k = [], [], 0
        for s in strings:
            idx = [index[c] for c in s]
            c = logp[np.arange(k, k + len(s)), idx] - logq[idx]
            contribs.append(c)
            tot.append(c.sum())
            k += len(s)
        return np.array(tot), contribs

    cur_score, cur_contrib = score(current)
    for _ in range(max_steps):
        if not active:
            break
        cands = {i: candidates(current[i], cur_contrib[i], alphabet) for i in active}
        flat = [s for i in active for s in cands[i]]
        scores, contribs = score(flat)
        k, nxt = 0, []
        for i in active:
            m = len(cands[i])
            if m == 0:
                continue
            j = int(np.argmax(scores[k:k + m]))
            gain = float(scores[k + j] - cur_score[i])
            if gain > 0:
                current[i] = cands[i][j]
                paths[i].append((current[i], gain))
                cur_score[i] = scores[k + j]
                cur_contrib[i] = contribs[k + j]
                nxt.append(i)
            k += m
        active = nxt
    return paths


def apply_delta(row: str, path: Sequence[tuple[str, float]], delta: float) -> str:
    """Follow the path while each step's gain exceeds delta."""
    out = row
    for s, g in path:
        if g <= delta:
            break
        out = s
    return out
