"""Grid runner: evaluate repair methods over format x level x rate x seed.

A method is a callable `rows -> Repair`. It receives only the (partly corrupted) input rows,
never the ground truth, and returns one output string per row plus optional detection and
localisation verdicts. The runner owns dataset construction and scoring.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import math
import statistics
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path

from . import baselines
from .api import Method, Repair
from .data import LEVELS, make_dataset
from .formats import FIXED_WIDTH, MUTATED_FORMATS
from .metrics import evaluate
from .probes import PROBES

DEFAULT_RATES = (0.1, 0.3, 0.5)
DEFAULT_SEEDS = (1, 2, 3, 4, 5)
KEYS = ("method", "fmt", "level", "rate")


def do_nothing(rows: Sequence[str]) -> Repair:
    """Floor baseline: return every row unchanged."""
    return Repair(list(rows))


METHODS: dict[str, Method] = {
    "do_nothing": do_nothing,
    "position_consensus": baselines.position_consensus,
    "shape_template": baselines.shape_template,
    "nearest_neighbour": baselines.nearest_neighbour,
    "ngram_lm": baselines.ngram_lm,
    "masked_lr": baselines.masked_lr,
    "masked_rf": baselines.masked_rf,
}

# Not baselines: an ablation variant and detection-only probes (see probes.py). Selectable with
# --methods but never part of the default baseline set.
VARIANTS: dict[str, Method] = {"ngram_lm_insample": baselines.ngram_lm_insample}
ALL: dict[str, Method] = {**METHODS, **VARIANTS, **PROBES}


def run_grid(
    methods: dict[str, Method],
    formats: Iterable[str] = FIXED_WIDTH,
    levels: Iterable[str] = LEVELS,
    rates: Iterable[float] = DEFAULT_RATES,
    seeds: Iterable[int] = DEFAULT_SEEDS,
) -> list[dict]:
    """One result row per (method, fmt, level, rate, seed). Each dataset is built once and
    shared across methods, so methods are compared on identical inputs."""
    out: list[dict] = []
    for fmt, level, rate, seed in itertools.product(formats, levels, rates, seeds):
        ds = make_dataset(fmt, level, rate, seed)
        for name, method in methods.items():
            res = method(ds.rows)
            scores = evaluate(ds, res.repaired, res.flagged, res.suspects)
            out.append({"method": name, "fmt": fmt, "level": level, "rate": rate,
                        "seed": seed, **scores})
    return out


def summarise(results: list[dict]) -> list[dict]:
    """Mean and sample std over seeds for each (method, fmt, level, rate) cell.
    NaN scores (undefined metrics) are skipped; a cell with none stays NaN."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in results:
        groups[tuple(r[k] for k in KEYS)].append(r)
    metrics = [k for k in results[0] if k not in KEYS and k != "seed"] if results else []
    rows = []
    for key, grp in groups.items():
        row = dict(zip(KEYS, key), n_seeds=len(grp))
        for m in metrics:
            vals = [g[m] for g in grp if not math.isnan(g[m])]
            row[f"{m}_mean"] = statistics.fmean(vals) if vals else float("nan")
            row[f"{m}_std"] = statistics.stdev(vals) if len(vals) > 1 else float("nan")
        rows.append(row)
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    if not rows:
        raise ValueError("no rows to write")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--formats", nargs="+", default=list(FIXED_WIDTH), choices=MUTATED_FORMATS)
    ap.add_argument("--levels", nargs="+", default=list(LEVELS), choices=LEVELS)
    ap.add_argument("--rates", nargs="+", type=float, default=list(DEFAULT_RATES))
    ap.add_argument("--seeds", nargs="+", type=int, default=list(DEFAULT_SEEDS))
    ap.add_argument("--methods", nargs="+", default=list(METHODS), choices=list(ALL))
    ap.add_argument("--out", type=Path, default=Path("results"))
    args = ap.parse_args(argv)

    results = run_grid({m: ALL[m] for m in args.methods}, args.formats, args.levels,
                       args.rates, args.seeds)
    write_csv(results, args.out / "runs.csv")
    summary = summarise(results)
    write_csv(summary, args.out / "summary.csv")
    print(f"{len(results)} runs, {len(summary)} cells -> {args.out}")


if __name__ == "__main__":
    main()
