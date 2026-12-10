"""Revised repair search, locate then repair (docs/VARIANT_STUDY.md, deviation 7).

One masked pass gives each position's surprisal -log p(char | context). The most surprising
position p is edited first. Candidate operations at p: substitute any character, delete the
character, insert any character before it. Each is scored by a single local term, the masked
log-probability at p in the edited row, minus the observed character's term at p before the
edit (no neighbour terms). The masked distribution at p does not depend on the character placed
there, so one extra pass per operation type suffices. Each step records (row after, surprisal
of p, gain); the output for a threshold tau and an edit cost lambda follows the path while the
step's surprisal exceeds tau and its gain exceeds lambda.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np

from .scorers import Scorer

MAX_STEPS = 4
TAUS = (2.0, 3.0, 4.0, 6.0, 8.0, 12.0)
LAMBDAS = (0.0, 1.0, 2.0, 4.0, 8.0)


def search(
    rows: Sequence[str],
    scorer: Scorer,
    head: Callable[[np.ndarray], np.ndarray],
    max_steps: int = MAX_STEPS,
    tau_min: float = min(TAUS),
) -> list[list[tuple[str, float, float]]]:
    alphabet = scorer.enc.alphabet
    index = scorer.enc.index
    paths: list[list[tuple[str, float, float]]] = [[] for _ in rows]
    current = list(rows)
    active = [i for i, r in enumerate(rows) if r]

    def passes(strings: list[str]) -> list[np.ndarray]:
        if not strings:
            return []
        lp = head(scorer.raw_ctxs(strings))
        out, k = [], 0
        for s in strings:
            out.append(lp[k:k + len(s)])
            k += len(s)
        return out

    for _ in range(max_steps):
        if not active:
            break
        cur = passes([current[i] for i in active])
        plan = []
        for i, lp in zip(active, cur):
            r = current[i]
            obs = lp[np.arange(len(r)), [index[c] for c in r]]
            p = int(np.argmax(-obs))
            if -obs[p] <= tau_min:
                continue
            dele = r[:p] + r[p + 1:]
            ins = r[:p] + alphabet[0] + r[p:]  # the masked distribution at p ignores this char
            plan.append((i, p, float(-obs[p]), float(obs[p]), lp[p], dele, ins))
        extra = passes([d for *_, d, _ in plan if d] + [x for *_, x in plan])
        dl = [e for e in extra[: sum(1 for *_, d, _ in plan if d)]]
        il = extra[len(dl):]
        nxt, kd = [], 0
        for k, (i, p, surprise, base, lp_p, dele, ins) in enumerate(plan):
            r = current[i]
            sub = lp_p.copy()
            sub[index[r[p]]] = -np.inf
            a = int(np.argmax(sub))
            options = [(float(sub[a]) - base, r[:p] + alphabet[a] + r[p + 1:])]
            if dele:
                q = min(p, len(dele) - 1)
                options.append((float(dl[kd][q, index[dele[q]]]) - base, dele))
                kd += 1
            b = int(np.argmax(il[k][p]))
            options.append((float(il[k][p, b]) - base, r[:p] + alphabet[b] + r[p:]))
            gain, new = max(options, key=lambda o: o[0])
            if gain <= 0:
                continue
            current[i] = new
            paths[i].append((new, surprise, gain))
            nxt.append(i)
        active = nxt
    return paths


def apply_params(row: str, path: Sequence[Sequence], tau: float, lam: float) -> str:
    out = row
    for s, surprise, gain in path:
        if surprise <= tau or gain <= lam:
            break
        out = s
    return out


def param_grid() -> list[tuple[float, float]]:
    return [(t, lam) for t in TAUS for lam in LAMBDAS]
