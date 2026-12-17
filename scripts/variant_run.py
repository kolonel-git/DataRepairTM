"""Run the variant study (docs/VARIANT_STUDY.md).

Stage `g1`: masked exact-character prediction, every grid configuration of the given scorers.
Stage `g2`: repair search for given (scorer, configuration, head) triples.
Each task is one dataset; inside it, rows are split into 5 folds and every row is scored by a
model that did not train on it. Results are appended to JSONL files; finished tasks are skipped.
"""

from __future__ import annotations

import argparse
import importlib
import itertools
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from datarepair.data import LEVELS
from datarepair.variants import repair2
from datarepair.variants.datasets import MODES, make_dataset
from datarepair.variants.features import char_class
from datarepair.variants.fresh import FRESH_FORMATS
from datarepair.variants.repair import search, unigram_logq
from datarepair.variants.scorers import (
    FRESH_KAPPAS,
    GRIDS,
    KAPPAS,
    SCORERS,
    config_name,
    heads,
)

for _mod in ("tm_coalesced", "tm_convolutional", "tm_graph"):
    try:
        importlib.import_module(f"datarepair.variants.{_mod}")
    except ImportError:
        pass

DEV_FORMATS = ("date", "time", "isbn", "url")
CONFIRM_FORMATS = ("ipv4", "ipv6")
INNER_FOLDS = 5
ECE_BINS = 15


def inner_folds(n: int) -> np.ndarray:
    perm = np.random.default_rng(1).permutation(n)
    f = np.empty(n, int)
    f[perm] = np.arange(n) % INNER_FOLDS
    return f


def dataset_specs(formats, rates, seeds, modes=MODES, levels=LEVELS, folds=("A", "B")):
    return [{"mode": m, "fmt": f, "level": lv, "rate": r, "seed": s, "fold": fo}
            for m, f, lv, r, s, fo in itertools.product(modes, formats, levels, rates, seeds, folds)]


def task_key(t: dict) -> str:
    key = "|".join(str(t[k]) for k in ("stage", "scorer", "config", "head", "mode", "fmt",
                                       "level", "rate", "seed", "fold"))
    return key + ("|v2" if t.get("repair") == "v2" else "")


def _build(t: dict):
    ds = make_dataset(t["mode"], t["fmt"], t["level"], t["rate"], t["seed"], t["fold"])
    alphabet = sorted(set("".join(ds.rows)))
    return ds, alphabet


def _ctype(c: str) -> str:
    k = char_class(c)
    return "digit" if k == "d" else ("letter" if k in ("l", "u") else "other")


def run_g1(t: dict) -> dict:
    t0 = time.perf_counter()
    ds, alphabet = _build(t)
    rows = list(ds.rows)
    fold = inner_folds(len(rows))
    cls = SCORERS[t["scorer"]]
    raw: list = [None] * len(rows)
    fit_s = 0.0
    for k in range(INNER_FOLDS):
        train = [r for r, f in zip(rows, fold) if f != k]
        test = [i for i in range(len(rows)) if fold[i] == k]
        a = time.perf_counter()
        sc = cls(alphabet, **t["params"]).fit(train)
        fit_s += time.perf_counter() - a
        for i, v in zip(test, sc.raw([rows[i] for i in test])):
            raw[i] = v
    T = getattr(sc, "T", None)
    kappas = FRESH_KAPPAS if t["fmt"] in FRESH_FORMATS else KAPPAS
    out_heads = {}
    for hname, h in heads(cls.kind, T, kappas).items():
        recs = []
        ece = np.zeros((ECE_BINS, 3))
        for i, row in enumerate(rows):
            if row != ds.clean[i] or not row:
                continue
            lp = h(raw[i])
            idx = [sc.enc.index[c] for c in row]
            obs = lp[np.arange(len(row)), idx]
            top = lp.argmax(axis=1)
            conf = np.exp(lp.max(axis=1))
            corr = top == np.array(idx)
            rec = {"id": ds.ids[i], "original": ds.clean[i], "ll": float(-obs.sum()),
                   "n": len(row), "top1": int(corr.sum())}
            for ct in ("digit", "letter", "other"):
                m = np.array([_ctype(c) == ct for c in row])
                rec[f"ll_{ct}"] = float(-obs[m].sum())
                rec[f"n_{ct}"] = int(m.sum())
                rec[f"top1_{ct}"] = int(corr[m].sum())
            recs.append(rec)
            b = np.minimum((conf * ECE_BINS).astype(int), ECE_BINS - 1)
            np.add.at(ece, (b, 0), 1)
            np.add.at(ece, (b, 1), conf)
            np.add.at(ece, (b, 2), corr.astype(float))
        out_heads[hname] = {"rows": recs, "ece": ece.tolist()}
    return {**t, "heads": out_heads, "fit_seconds": fit_s,
            "seconds": time.perf_counter() - t0, "model_size": getattr(sc, "size", None)}


def run_g2(t: dict) -> dict:
    t0 = time.perf_counter()
    ds, alphabet = _build(t)
    rows = list(ds.rows)
    if t["scorer"] == "shape_template":  # reference repairer: fixed output, delta irrelevant
        from datarepair.baselines import shape_template

        out = shape_template(rows).repaired
        big = [1e9, 1e9] if t.get("repair") == "v2" else [1e9]
        recs = [{"id": i, "original": c, "input": r, "path": [[o, *big]] if o != r else []}
                for i, c, r, o in zip(ds.ids, ds.clean, rows, out)]
        return {**t, "rows": recs, "seconds": time.perf_counter() - t0}
    fold = inner_folds(len(rows))
    cls = SCORERS[t["scorer"]]
    recs = []
    for k in range(INNER_FOLDS):
        train = [r for r, f in zip(rows, fold) if f != k]
        test = [i for i in range(len(rows)) if fold[i] == k]
        sc = cls(alphabet, **t["params"]).fit(train)
        h = heads(cls.kind, getattr(sc, "T", None))[t["head"]]
        if t.get("repair") == "v2":
            paths = repair2.search([rows[i] for i in test], sc, h)
        else:
            paths = search([rows[i] for i in test], sc, h, unigram_logq(train, alphabet))
        for i, p in zip(test, paths):
            recs.append({"id": ds.ids[i], "original": ds.clean[i], "input": rows[i],
                         "path": p})
    return {**t, "rows": recs, "seconds": time.perf_counter() - t0}


def _run(t: dict) -> dict:
    return run_g1(t) if t["stage"] == "g1" else run_g2(t)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=("g1", "g2"))
    ap.add_argument("--scorers", nargs="+", required=True)
    ap.add_argument("--configs", nargs="*", help="g1: restrict to these config names; "
                    "g2: scorer=config=head triples")
    ap.add_argument("--formats", nargs="+", default=list(DEV_FORMATS))
    ap.add_argument("--rates", nargs="+", type=float, default=[0.3])
    ap.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--modes", nargs="+", default=list(MODES))
    ap.add_argument("--folds", nargs="+", default=["A", "B"])
    ap.add_argument("--tm-seed", type=int, default=None, help="override the TM seed")
    ap.add_argument("--repair", choices=("v1", "v2"), default="v1",
                    help="g2 search: v1 registered, v2 revised (VARIANT_STUDY deviation 7)")
    ap.add_argument("--limit", type=int, default=None, help="pilot: first N tasks only")
    ap.add_argument("--procs", type=int, default=20)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    specs = dataset_specs(args.formats, args.rates, args.seeds, args.modes, folds=args.folds)
    tasks = []
    if args.stage == "g1":
        for s in args.scorers:
            for p in GRIDS[s]:
                p = dict(p)
                if args.tm_seed is not None and "seed" in p:
                    p["seed"] = args.tm_seed
                if args.configs and config_name(p) not in args.configs:
                    continue
                tasks += [dict(stage="g1", scorer=s, config=config_name(p), params=p,
                               head="all", **d) for d in specs]
    else:
        for triple in args.configs:
            s, c, h = triple.split("=")
            if s == "shape_template":
                tasks += [dict(stage="g2", scorer=s, config=c, params={}, head=h,
                               repair=args.repair, **d) for d in specs]
                continue
            p = next(dict(q) for q in GRIDS[s] if config_name(q) == c)
            if args.tm_seed is not None and "seed" in p:
                p["seed"] = args.tm_seed
                c = config_name(p)
            tasks += [dict(stage="g2", scorer=s, config=c, params=p, head=h, repair=args.repair, **d)
                      for d in specs]
    if args.limit:
        tasks = tasks[: args.limit]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.out.exists():
        with args.out.open(encoding="utf-8") as fh:
            done = {task_key(json.loads(line)) for line in fh}
    todo = [t for t in tasks if task_key(t) not in done]
    print(f"{len(tasks)} tasks, {len(todo)} to run, {args.procs} processes", flush=True)
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    t0 = time.time()
    with Pool(args.procs) as pool, args.out.open("a", encoding="utf-8") as fh:
        for n, res in enumerate(pool.imap_unordered(_run, todo), 1):
            fh.write(json.dumps(res) + "\n")
            fh.flush()
            if n % 10 == 0 or n == len(todo):
                print(f"{n}/{len(todo)} done, {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
