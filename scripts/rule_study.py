"""Readability of the coalesced TM's rules (docs/RULE_STUDY.md). Prints Markdown."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
from phase3_run import FORMATS, INNER_FOLDS, TM_PARAMS, _data, pool_path

from datarepair.variants.tm_coalesced import load_pool, scorer_from_pool

KS = (1, 2, 4, 8, 16, 32, 64, 128)
POOLS = Path("results/phase3/pools")


def top_k_weights(w: np.ndarray, k: int, nonempty: np.ndarray) -> np.ndarray:
    """Per class (column) keep the k non-empty clauses with the largest absolute weight."""
    out = np.zeros_like(w)
    for c in range(w.shape[1]):
        size = np.where(nonempty, np.abs(w[:, c]), -1.0)  # empty clauses never fire
        keep = np.argsort(-size, kind="stable")[:k]
        out[keep, c] = w[keep, c]
    return out


def rule_text(pool, i: int, names) -> str:
    def lit(f, v):
        return f"{f}={v!r}"

    pos = [lit(*names[j]) for j in np.flatnonzero(pool.pos[:, i])]
    neg = ["NOT " + lit(*names[j]) for j in np.flatnonzero(pool.neg[:, i])]
    return " AND ".join(pos + neg)


def main() -> None:
    size, comp, examples = {}, {}, []
    for fmt in FORMATS:
        lits, n_clauses, negated, total_lits = [], [], 0, 0
        agree = Counter()
        correct = Counter()
        n = 0
        for fold in ("A", "B"):
            t = {"mode": "db", "fmt": fmt, "level": "single", "rate": 0.3, "seed": 1,
                 "fold": fold}
            ds, rows, alphabet, inner = _data(t)
            for k in range(INNER_FOLDS):
                pool = load_pool(pool_path(POOLS, t, k))
                sc = scorer_from_pool(alphabet, TM_PARAMS, pool)
                per = (pool.pos + pool.neg).sum(axis=0)
                lits += per[pool.nonempty].tolist()
                n_clauses.append(int(pool.nonempty.sum()))
                negated += int(pool.neg.sum())
                total_lits += int(per.sum())
                test = [rows[i] for i in range(len(rows))
                        if inner[i] == k and rows[i] == ds.clean[i]]
                if not test:
                    continue
                y = np.array([sc.enc.index[c] for r in test for c in r])
                full_w = pool.w
                full = sc.raw_ctxs(test).argmax(axis=1)
                n += len(y)
                correct["full"] += int((full == y).sum())
                for kk in KS:
                    pool.w = top_k_weights(full_w, kk, pool.nonempty)
                    got = sc.raw_ctxs(test).argmax(axis=1)
                    agree[kk] += int((got == full).sum())
                    correct[kk] += int((got == y).sum())
                pool.w = full_w
                if fold == "A" and k == 0 and fmt in ("date", "url"):
                    char = Counter("".join(ds.clean)).most_common(1)[0][0]
                    col = sc.enc.index[char]
                    live = np.where(pool.nonempty, pool.w[:, col], -np.inf)
                    for i in np.argsort(-live, kind="stable")[:3]:
                        examples.append((fmt, char, float(pool.w[i, col]),
                                         rule_text(pool, int(i), sc.enc.names)))
        size[fmt] = (np.mean(n_clauses), np.median(lits), negated / total_lits)
        comp[fmt] = ({kk: (agree[kk] / n, correct[kk] / n) for kk in KS}, correct["full"] / n, n)

    print("## Size\n\n| format | non-empty clauses | median literals | negated share |")
    print("|---|---|---|---|")
    for fmt, (c, m, s) in size.items():
        print(f"| {fmt} | {c:.0f} | {m:.0f} | {s:.2f} |")
    print("\n## Top-k clauses per character: agreement with full model / top-1 accuracy\n")
    print("| format | characters | full accuracy | " + " | ".join(f"k={k}" for k in KS)
          + " | smallest k >= 95% |\n|" + "---|" * (len(KS) + 4))
    for fmt, (by_k, acc, n) in comp.items():
        ok = next((str(k) for k in KS if by_k[k][0] >= 0.95), "none")
        cells = " | ".join(f"{by_k[k][0]:.2f} / {by_k[k][1]:.2f}" for k in KS)
        print(f"| {fmt} | {n} | {acc:.2f} | {cells} | {ok} |")
    print("\n## Example rules\n")
    for fmt, char, w, text in examples:
        print(f"- **{fmt}**, character `{char}`, weight {w:+.0f}: {text}")


if __name__ == "__main__":
    main()
