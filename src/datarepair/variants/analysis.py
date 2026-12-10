"""Analysis of the variant study (docs/VARIANT_STUDY.md): selection, G0, G1, G2, calibration."""

from __future__ import annotations

import json
import math
import random
import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path

from ..data import Dataset
from ..metrics import pooled_scores, row_outcomes
from ..selection import select
from . import repair2
from .repair import DELTAS, apply_delta

FOLDS = ("A", "B")
OTHER = {"A": "B", "B": "A"}


TASK_FIELDS = ("stage", "scorer", "config", "head", "mode", "fmt", "level", "rate", "seed",
               "fold", "repair")


def load(paths: Iterable[Path]) -> list[dict]:
    """Task records; a task written twice (an overlapping restart) is kept once."""
    out: dict[tuple, dict] = {}
    for p in paths:
        with Path(p).open(encoding="utf-8") as fh:
            for line in fh:
                t = json.loads(line)
                out.setdefault(tuple(str(t.get(k)) for k in TASK_FIELDS), t)
    return list(out.values())


# ------------------------------------------------------------------ G1 selection


def g1_select(tasks: Sequence[dict], scorer: str, rate: float = 0.3,
              seeds: Sequence[int] = (1, 2, 3)) -> dict[str, tuple[str, str]]:
    """Per dev fold: (config, head) with the lowest pooled dev log-loss on clean characters."""
    tot: dict[tuple, list[float]] = defaultdict(lambda: [0.0, 0])
    for t in tasks:
        if t["scorer"] != scorer or t["rate"] != rate or t["seed"] not in seeds:
            continue
        for h, d in t["heads"].items():
            acc = tot[(t["fold"], t["config"], h)]
            acc[0] += sum(r["ll"] for r in d["rows"])
            acc[1] += sum(r["n"] for r in d["rows"])
    out = {}
    for f in FOLDS:
        cands = {(c, h): v[0] / v[1] for (ff, c, h), v in tot.items() if ff == f and v[1]}
        out[f] = min(cands, key=lambda k: (cands[k], k))
    return out


def g1_records(tasks: Sequence[dict], scorer: str, choice: dict[str, tuple[str, str]],
               rate: float = 0.3, seeds: Sequence[int] = (1, 2, 3)) -> list[dict]:
    """Cross-fitted test rows: the configuration chosen on one fold, scored on the other."""
    out = []
    for t in tasks:
        if t["scorer"] != scorer or t["rate"] != rate or t["seed"] not in seeds:
            continue
        c, h = choice[OTHER[t["fold"]]]
        if t["config"] != c:
            continue
        for r in t["heads"][h]["rows"]:
            out.append({**r, "fmt": t["fmt"], "mode": t["mode"], "level": t["level"],
                        "seed": t["seed"], "fold": t["fold"]})
    return out


def cluster(records: Sequence[dict], num: str = "ll", den: str = "n",
            keep=lambda r: True) -> dict[tuple, float]:
    """Per (fmt, mode, original): pooled num/den over the original's appearances."""
    acc: dict[tuple, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for r in records:
        if keep(r) and r[den]:
            a = acc[(r["fmt"], r["mode"], r["original"])]
            a[0] += r[num]
            a[1] += r[den]
    return {k: v[0] / v[1] for k, v in acc.items() if v[1]}


def bootstrap_ci(values: dict[tuple, float], n_boot: int = 5000, seed: int = 1,
                 alpha: float = 0.05) -> tuple[float, float, float, int]:
    """Mean and two-sided CI, resampling clusters within (fmt, mode) strata."""
    strata: dict[tuple, list[float]] = defaultdict(list)
    for k, v in sorted(values.items()):
        strata[k[:2]].append(v)
    n = sum(len(v) for v in strata.values())
    rng = random.Random(seed)
    boot = []
    for _ in range(n_boot):
        s = 0.0
        for vals in strata.values():
            s += sum(rng.choice(vals) for _ in vals)
        boot.append(s / n)
    boot.sort()
    lo = boot[int(alpha / 2 * n_boot)]
    hi = boot[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]
    return statistics.fmean(values.values()), lo, hi, n


def paired(a: dict, b: dict, **kw) -> tuple[float, float, float, int]:
    keys = a.keys() & b.keys()
    if keys != a.keys() or keys != b.keys():
        raise ValueError("unpaired clusters")
    return bootstrap_ci({k: a[k] - b[k] for k in keys}, **kw)


def ece(tasks: Sequence[dict], scorer: str, choice, head_override: str | None = None,
        rate: float = 0.3) -> float:
    bins = None
    for t in tasks:
        if t["scorer"] != scorer or t["rate"] != rate:
            continue
        c, h = choice[OTHER[t["fold"]]]
        if t["config"] != c:
            continue
        e = t["heads"][head_override or h]["ece"]
        bins = e if bins is None else [[x + y for x, y in zip(p, q)] for p, q in zip(bins, e)]
    n = sum(b[0] for b in bins)
    return sum(abs(b[1] - b[2]) for b in bins if b[0]) / n


# ------------------------------------------------------------------ G2


def _dataset(t: dict) -> Dataset:
    from .datasets import make_dataset
    return make_dataset(t["mode"], t["fmt"], t["level"], t["rate"], t["seed"], t["fold"])


def _apply(t: dict, row: str, path, param) -> str:
    if t.get("repair") == "v2":
        return repair2.apply_params(row, path, *param)
    return apply_delta(row, path, param)


def param_grid(tasks: Sequence[dict]) -> dict[str, object]:
    """Abstention parameters by name, with a size for selection ties (larger = preferred)."""
    if tasks and tasks[0].get("repair") == "v2":
        return {f"t{t:g}_l{lam:g}": (t, lam) for t, lam in repair2.param_grid()}
    return {f"d{d:g}": d for d in DELTAS}


def _tie_size(param) -> float:
    return -(param[0] * 1000 + param[1]) if isinstance(param, tuple) else -param


def g2_outcomes(tasks: Sequence[dict], param) -> list[dict]:
    """Per-row outcome records (metrics.row_outcomes) at an abstention parameter."""
    out = []
    for t in tasks:
        ds = _dataset(t)
        by_id = {r["id"]: r for r in t["rows"]}
        rep = [_apply(t, row, by_id[i]["path"], param) for row, i in zip(ds.rows, ds.ids)]
        for r in row_outcomes(ds, rep):
            out.append({**r, "mode": t["mode"], "method": t["scorer"]})
    return out


def g2_select_delta(tasks: Sequence[dict]) -> dict[str, object]:
    """Per dev fold: abstention parameter by `selection.select` (max repair_exact, damage <=
    0.01), ties to the more conservative parameter."""
    grid = param_grid(tasks)
    out = {}
    for f in FOLDS:
        dev = [t for t in tasks if t["fold"] == f]
        recs = {n: g2_outcomes(dev, p) for n, p in grid.items()}
        best, _ = select(recs, {n: _tie_size(p) for n, p in grid.items()}, f)
        out[f] = grid[best]
    return out


def g2_test(tasks: Sequence[dict], deltas: dict[str, float]) -> list[dict]:
    out = []
    for f in FOLDS:
        out += g2_outcomes([t for t in tasks if t["fold"] == f], deltas[OTHER[f]])
    return out


def exact_by_cluster(records: Sequence[dict], keep=lambda r: True) -> dict[tuple, float]:
    acc: dict[tuple, list[float]] = defaultdict(list)
    for r in records:
        if r["corrupted"] and keep(r):
            acc[(r["fmt"], r["mode"], r["original"], r["level"])].append(float(r["correct"]))
    return {k: statistics.fmean(v) for k, v in acc.items()}


def summary(records: Sequence[dict]) -> dict[str, float]:
    s = pooled_scores(records)
    s["row_accuracy"] = sum(r["correct"] for r in records) / len(records) if records else math.nan
    return s
