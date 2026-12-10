"""Phase 2 grid: every TM configuration on every fold dataset (docs/TM_DESIGN.md, D-043).

48 configurations x 2 folds x 3 formats x 3 levels x 3 rates x 5 seeds. Each task writes one
JSON line with the row flags, position suspects, out-of-fold flags and rule faithfulness, so
outcomes can be rebuilt from the deterministic fold datasets. Resumable: tasks already in the
output file are skipped. Selection and scoring happen afterwards (scripts/tm_report.py).

    .venv/Scripts/python.exe scripts/tm_grid.py --workers 20 --out results/tm_grid
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import time
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")  # one thread per worker process

from datarepair.data import LEVELS  # noqa: E402
from datarepair.formats import FIXED_WIDTH  # noqa: E402
from datarepair.runner import DEFAULT_RATES, DEFAULT_SEEDS  # noqa: E402
from datarepair.splits import FOLDS, make_fold_dataset  # noqa: E402

GRID_AXES = {
    "clauses": (40, 100),
    "T": (20, 50),
    "s": (3.0, 5.0),
    "theta": (0.0, -0.25, -0.5),
    "rounds": (2, 3),
}


def grid():
    from datarepair.tm.detect import TMConfig

    keys = list(GRID_AXES)
    return [TMConfig(**dict(zip(keys, vals))) for vals in itertools.product(*GRID_AXES.values())]


def config_name(cfg) -> str:
    return f"c{cfg.clauses}_T{cfg.T}_s{cfg.s:g}_th{cfg.theta:g}_r{cfg.rounds}"


def task_key(t) -> str:
    fold, fmt, level, rate, seed, name = t
    return f"{fold}|{fmt}|{level}|{rate}|{seed}|{name}"


def run_task(t):
    from datarepair.tm.detect import detect
    from datarepair.tm.rules import faithfulness

    fold, fmt, level, rate, seed, name = t
    cfg = {config_name(c): c for c in grid()}[name]
    ds = make_fold_dataset(fmt, level, rate, seed, fold)
    t0 = time.perf_counter()
    res = detect(ds.rows, cfg)
    f = faithfulness(res, cfg.theta)
    return {
        "key": task_key(t), "fold": fold, "fmt": fmt, "level": level, "rate": rate,
        "seed": seed, "config": name, "size": cfg.size,
        "flagged": [bool(x) for x in res.final_flags],
        "oof": [bool(x) for x in res.oof_flags],
        "suspects": [sorted(s) for s in res.repair.suspects],
        "n_kept": int(res.kept.sum()),
        "faith_k": f.k, "faith_agreement": f.agreement, "faith_reproduction": f.reproduction,
        "faith_rules": f.n_rules, "faith_literals": f.literals_mean,
        "full_set_exact": f.full_set_exact,
        "seconds": time.perf_counter() - t0,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=20)
    ap.add_argument("--out", type=Path, default=Path("results/tm_grid"))
    ap.add_argument("--limit", type=int, default=0, help="run only the first N tasks (smoke)")
    args = ap.parse_args()

    names = [config_name(c) for c in grid()]
    tasks = list(itertools.product(FOLDS, FIXED_WIDTH, LEVELS, DEFAULT_RATES, DEFAULT_SEEDS,
                                   names))
    if args.limit:
        tasks = tasks[: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "tasks.jsonl"
    done = set()
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            done = {json.loads(line)["key"] for line in fh if line.strip()}
    todo = [t for t in tasks if task_key(t) not in done]
    print(f"{len(tasks)} tasks, {len(done)} done, {len(todo)} to run", flush=True)

    from multiprocessing import Pool

    t0 = time.perf_counter()
    with Pool(args.workers) as pool, path.open("a", encoding="utf-8") as fh:
        for i, rec in enumerate(pool.imap_unordered(run_task, todo, chunksize=1), 1):
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            if i % 200 == 0 or i == len(todo):
                el = time.perf_counter() - t0
                print(f"{i}/{len(todo)} done, {el / 60:.1f} min, "
                      f"eta {(len(todo) - i) * el / i / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
