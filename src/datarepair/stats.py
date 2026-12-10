"""Statistics clustered by original (docs/SPLIT_DESIGN.md, step 7).

Seeds, levels and rates reuse the same originals, so the unit of evidence is the distinct original
(cluster key: format plus original text), never the run. Pure Python, seeded, deterministic.
"""

from __future__ import annotations

import math
import random
import statistics
from collections import defaultdict
from collections.abc import Callable, Sequence

Cluster = tuple[str, str]  # (fmt, original)


def _binom_cdf(x: int, n: int, p: float) -> float:
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 1.0 if x >= n else 0.0
    return sum(math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(x + 1))


def clopper_pearson_upper(x: int, n: int, alpha: float = 0.05) -> float:
    """One-sided exact upper bound: the largest p with P(X <= x | n, p) >= alpha."""
    if not 0 <= x <= n or n == 0:
        raise ValueError(f"need 0 <= x <= n and n > 0, got x={x}, n={n}")
    if x == n:
        return 1.0
    lo, hi = x / n, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if _binom_cdf(x, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def cluster_means(
    records: Sequence[dict], value: Callable[[dict], float], keep: Callable[[dict], bool]
) -> dict[Cluster, float]:
    """Average `value` over each cluster's appearances among the records that pass `keep`."""
    groups: dict[Cluster, list[float]] = defaultdict(list)
    for r in records:
        if keep(r):
            groups[(r["fmt"], r["original"])].append(value(r))
    return {c: statistics.fmean(v) for c, v in groups.items()}


def _stratified_bootstrap(
    values: dict[Cluster, float], n_boot: int, seed: int
) -> list[float]:
    """Bootstrap the mean over clusters, resampling clusters within each format."""
    by_fmt: dict[str, list[float]] = defaultdict(list)
    for (fmt, _), v in sorted(values.items()):
        by_fmt[fmt].append(v)
    total = sum(len(v) for v in by_fmt.values())
    rng = random.Random(seed)
    out = []
    for _ in range(n_boot):
        s = 0.0
        for vals in by_fmt.values():
            s += sum(rng.choice(vals) for _ in vals)
        out.append(s / total)
    out.sort()
    return out


def _quantile(sorted_vals: list[float], q: float) -> float:
    i = min(len(sorted_vals) - 1, max(0, math.floor(q * len(sorted_vals))))
    return sorted_vals[i]


def noninferiority(
    method: Sequence[dict],
    reference: Sequence[dict],
    margin: float = 0.05,
    alpha: float = 0.05,
    n_boot: int = 10_000,
    seed: int = 1,
) -> dict[str, float]:
    """Paired one-sided test of `repair_exact` on corrupted rows (Phase 3 exit).

    Both record sets must cover the same corrupted mutants (same datasets). Each mutant's score
    is averaged over its appearances, the paired difference is bootstrapped over originals
    within format, and the method is non-inferior if the lower bound exceeds `-margin`.
    """
    def keep(r: dict) -> bool:
        return r["corrupted"]

    a = cluster_means(method, lambda r: float(r["correct"]), keep)
    b = cluster_means(reference, lambda r: float(r["correct"]), keep)
    if a.keys() != b.keys():
        raise ValueError("method and reference cover different mutants; not a paired comparison")
    diff = {c: a[c] - b[c] for c in a}
    boot = _stratified_bootstrap(diff, n_boot, seed)
    lower = _quantile(boot, alpha)
    return {
        "n_clusters": len(diff),
        "method": statistics.fmean(a.values()),
        "reference": statistics.fmean(b.values()),
        "diff": statistics.fmean(diff.values()),
        "lower": lower,
        "margin": margin,
        "noninferior": lower > -margin,
    }


def damage_bound(
    records: Sequence[dict],
    limit: float = 0.02,
    upper_limit: float = 0.04,
    alpha: float = 0.05,
    n_boot: int = 10_000,
    seed: int = 1,
) -> dict[str, float]:
    """Damage on clean rows, pooled over whatever the records cover (per level by D-036).

    Reports the cluster mean, its cluster-bootstrap upper bound, and a conservative
    Clopper-Pearson bound counting an original as damaged if any clean appearance was changed.
    """
    def keep(r: dict) -> bool:
        return not r["corrupted"]

    per = cluster_means(records, lambda r: float(not r["correct"]), keep)
    if not per:
        raise ValueError("no clean rows")
    boot = _stratified_bootstrap(per, n_boot, seed)
    mean = statistics.fmean(per.values())
    upper_boot = _quantile(boot, 1 - alpha)
    x = sum(v > 0 for v in per.values())
    upper_cp = clopper_pearson_upper(x, len(per), alpha)
    return {
        "n_clusters": len(per),
        "damage": mean,
        "upper_bootstrap": upper_boot,
        "damaged_originals": x,
        "upper_clopper_pearson": upper_cp,
        "passes": mean <= limit and max(upper_boot, upper_cp) <= upper_limit,
    }
