"""Phase 3 locate and repair (docs/PHASE3_STUDY.md). No function here receives clean rows.

Pipeline A is a noisy channel: candidate single edits at the most surprising positions, scored by
a pseudo-likelihood ratio of the edited row against the observed row plus a per-character damage
model fitted by EM without labels. Pipeline B fills the doubtful positions of a template alignment
with the scorer.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from .scorers import Scorer
from .vartemplate import TemplateRepair

N_POS = 3
MAX_STEPS = 4
T_GRID = (0.0, 1.0, 2.0, 4.0, 8.0)
C_GRID = (0.5, 0.8, 1.01)

SUB, DEL, INS = "sub", "del", "ins"  # edit to the observed row
EM_INIT_RATE = 0.01  # per character and kind; EM starts on the low-damage side
EM_TOL = 1e-8
EM_MAX_ITER = 500


@dataclass(frozen=True)
class Cand:
    kind: str  # SUB, DEL (observed char was inserted), INS (a char was deleted)
    observed: int  # alphabet index of the observed character (-1 for INS)
    g: float  # scorer term: log pseudo-likelihood ratio, edited row against observed row
    row: str  # the edited row
    n: int = 0  # length of the observed row (damage opportunities for the M-step)


@dataclass(frozen=True)
class Channel:
    """Per-character damage rates (PHASE3_STUDY, noise model): each clean character is independently substituted
    (r_sub) or deleted (r_del), or has a damage character inserted before it (r_ins)."""

    r_sub: float
    r_ins: float  # rate of inserted damage characters, undone by deleting (Cand DEL)
    r_del: float  # rate of deleted characters, undone by inserting (Cand INS)
    log_q_sub: np.ndarray  # distribution of the observed character after a substitution
    log_q_ins: np.ndarray  # distribution of an inserted (damage) character

    def w(self, c: Cand) -> float:
        if c.kind == SUB:
            return float(np.log(self.r_sub) + self.log_q_sub[c.observed])
        if c.kind == DEL:
            return float(np.log(self.r_ins) + self.log_q_ins[c.observed])
        return float(np.log(self.r_del))

    @property
    def w_none(self) -> float:
        return float(np.log(max(1.0 - self.r_sub - self.r_ins - self.r_del, 1e-12)))


class Scored:
    """Masked log-probabilities of strings under one scorer, cached by string."""

    def __init__(self, scorer: Scorer, head: Callable[[np.ndarray], np.ndarray]):
        self.scorer, self.head = scorer, head
        self.cache: dict[str, np.ndarray] = {}
        self._obs: dict[str, np.ndarray] = {}

    def add(self, strings: Sequence[str]) -> None:
        new = list(dict.fromkeys(s for s in strings if s not in self.cache))
        if not new:
            return
        logp = self.head(self.scorer.raw_ctxs(new))
        k = 0
        for s in new:
            self.cache[s] = logp[k:k + len(s)]
            k += len(s)

    def __getitem__(self, s: str) -> np.ndarray:
        return self.cache[s]

    def obs(self, s: str) -> np.ndarray:
        """log P(s_i | context of i in s) for every position i (the observed characters)."""
        v = self._obs.get(s)
        if v is None:
            index = self.scorer.enc.index
            v = self._obs[s] = self.cache[s][np.arange(len(s)), [index[c] for c in s]]
        return v


def candidates(rows: Sequence[str], scored: Scored) -> list[list[Cand]]:
    """Per row: the single edits at its `N_POS` most surprising positions, with their g terms.

    g is a local log likelihood ratio, clean-row hypothesis of the edit against the observed row.
    It covers the edited position and, for an insertion or deletion, one neighbour (the
    following character, or the preceding one at the row end). The neighbour is rescored in the
    edited row, where its position and field features carry the length change once; summing the
    whole row would count the length once per position. The clean character an edit introduces
    is unknown, so its term is marginalised: log P(any character other than a) for a
    substitution, log sum_b P(b) = 0 for an insertion. The character written is the argmax (the
    repair) and does not enter the evidence, so g has no max-over-b bias. A deleted observed
    character keeps its own term -log P(a); its identity is paid by the channel's q_ins.
    A deletion's g plus the reverse insertion's g is -log P(a | its context)."""
    alphabet = scored.scorer.enc.alphabet
    index = scored.scorer.enc.index
    scored.add([r for r in rows if r])
    # edited strings to score: deletions now, insertions in two passes (masked char, then row)
    sites: list[list[int]] = []
    pending: list[str] = []
    for row in rows:
        if not row:
            sites.append([])
            continue
        s = -scored.obs(row)
        order = [int(p) for p in np.argsort(-s, kind="stable")[:N_POS]]
        sites.append(order)
        for p in order:
            if len(row) > 1:
                pending.append(row[:p] + row[p + 1:])
            for i in (p, p + 1):  # the inserted character is masked, so any filler will do
                pending.append(row[:i] + alphabet[0] + row[i:])
    scored.add(pending)
    best: dict[tuple[str, int], str] = {}
    for row, order in zip(rows, sites):
        for p in order:
            for i in (p, p + 1):
                probe = row[:i] + alphabet[0] + row[i:]
                best[(row, i)] = alphabet[int(np.argmax(scored[probe][i]))]
    scored.add([row[:i] + b + row[i:] for (row, i), b in best.items()])

    out = []
    for row, order in zip(rows, sites):
        cands: list[Cand] = []
        seen: set[tuple[str, str]] = set()
        n = len(row)
        obs = scored.obs(row) if row else None
        for p in order:
            lp = scored[row][p]
            a = index[row[p]]
            if len(alphabet) > 1:
                v = lp.copy()
                v[a] = -np.inf
                b = int(np.argmax(v))
                new = row[:p] + alphabet[b] + row[p + 1:]
                other = float(np.logaddexp.reduce(v))  # log P(any character other than a)
                cands.append(Cand(SUB, a, other - float(lp[a]), new, n))
            if n > 1:
                new = row[:p] + row[p + 1:]
                q = min(p, len(new) - 1)  # neighbour in the edited row
                old = q + 1 if p < len(new) else q  # the same character in the observed row
                g = scored.obs(new)[q] - obs[old] - obs[p]
                if (DEL, new) not in seen:
                    seen.add((DEL, new))
                    cands.append(Cand(DEL, a, float(g), new, n))
            for i in (p, p + 1):
                new = row[:i] + best[(row, i)] + row[i:]
                if (INS, new) in seen:
                    continue
                seen.add((INS, new))
                nb = i + 1 if i < n else i - 1  # neighbour in the edited row
                old = i if i < n else i - 1
                # the inserted clean character is marginalised: log sum_b P(b | ctx) = 0
                cands.append(Cand(INS, -1, float(scored.obs(new)[nb] - obs[old]), new, n))
        out.append(cands)
    return out


def fit_channel(cand_sets: Sequence[Sequence[Cand]], n_classes: int) -> Channel:
    """EM over {no damage, each candidate} per row. Inputs are candidate sets only.

    The rates are per character: expected damage events of each kind divided by the number of
    characters of all rows (every character is an opportunity, including the positions that were
    not examined, whose responsibility is 0). Each row explains at most one event, so the rates
    cannot reach the degenerate r_sub + r_ins + r_del = 1."""
    r = {SUB: EM_INIT_RATE, DEL: EM_INIT_RATE, INS: EM_INIT_RATE}
    q_sub = np.full(n_classes, 1.0 / n_classes)
    q_ins = q_sub.copy()
    chars = sum(cs[0].n for cs in cand_sets if cs) or 1

    def channel() -> Channel:
        return Channel(r[SUB], r[DEL], r[INS], np.log(q_sub), np.log(q_ins))

    for _ in range(EM_MAX_ITER):
        ch = channel()
        tot = {SUB: 0.0, DEL: 0.0, INS: 0.0}
        sub = np.ones(n_classes)  # Dirichlet(1) prior
        ins = np.ones(n_classes)
        for cands in cand_sets:
            if not cands:
                continue
            z = np.array([ch.w_none] + [c.g + ch.w(c) for c in cands])
            z = np.exp(z - z.max())
            z /= z.sum()
            for resp, c in zip(z[1:], cands):
                tot[c.kind] += resp
                if c.kind == SUB:
                    sub[c.observed] += resp
                elif c.kind == DEL:
                    ins[c.observed] += resp
        new = {k: max(v / chars, 1e-12) for k, v in tot.items()}
        new_sub, new_ins = sub / sub.sum(), ins / ins.sum()
        delta = max(max(abs(new[k] - r[k]) for k in r), np.abs(new_sub - q_sub).max(),
                    np.abs(new_ins - q_ins).max())
        r, q_sub, q_ins = new, new_sub, new_ins
        if delta < EM_TOL:
            break
    return channel()


def search_a(rows: Sequence[str], scored: Scored, channel: Channel,
             first: Sequence[Sequence[Cand]] | None = None) -> list[list[tuple[str, float]]]:
    """Greedy path per row: [(row after step, log-odds of the step against no edit)]."""
    paths: list[list[tuple[str, float]]] = [[] for _ in rows]
    current = list(rows)
    active = list(range(len(rows)))
    for step in range(MAX_STEPS):
        if not active:
            break
        if step == 0 and first is not None:
            sets = [first[i] for i in active]
        else:
            sets = candidates([current[i] for i in active], scored)
        nxt = []
        for i, cands in zip(active, sets):
            if not cands:
                continue
            odds = [c.g + channel.w(c) - channel.w_none for c in cands]
            j = int(np.argmax(odds))
            if odds[j] > 0:
                current[i] = cands[j].row
                paths[i].append((current[i], float(odds[j])))
                nxt.append(i)
        active = nxt
    return paths


def apply_a(row: str, path: Sequence[Sequence], t: float) -> str:
    """Follow the path while each step's log-odds exceed t."""
    out = row
    for s, odds in path:
        if odds <= t:
            break
        out = s
    return out


def fill_b(rows: Sequence[str], template: TemplateRepair, scored: Scored, c: float) -> list[str]:
    """Replace each doubtful template-filled position (fill share < c), left to right, by the
    scorer's most likely character among the slot's accepted classes."""
    alphabet = scored.scorer.enc.alphabet
    out = list(template.rows)
    todo = [[f for f in fl if f.share < c] for fl in template.filled]
    depth = 0
    while True:
        live = [i for i, fl in enumerate(todo) if depth < len(fl)]
        if not live:
            return out
        scored.add([out[i] for i in live])
        for i in live:
            f = todo[i][depth]
            row = out[i]
            allowed = [k for k, ch in enumerate(alphabet) if f.allows(ch)]
            if not allowed:
                continue
            v = scored[row][f.pos]
            b = max(allowed, key=lambda k: (v[k], -k))
            out[i] = row[:f.pos] + alphabet[b] + row[f.pos + 1:]
        depth += 1
