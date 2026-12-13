"""Run Phase 3 (docs/PHASE3_STUDY.md).

Stage `fit`: train the coalesced TM of each dataset's five inner folds and cache the clause pools.
Stage `repair`: per dataset and scorer, candidates, per-inner-fold damage model, pipeline A paths,
pipeline B outputs, the routed template and the clean-template ceiling (evaluation only).
One task per dataset; results are appended to JSONL and finished tasks are skipped.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

from variant_run import inner_folds

from datarepair.data import LEVELS
from datarepair.variants import phase3
from datarepair.variants.datasets import MODES, make_dataset
from datarepair.variants.scorers import SCORERS, heads
from datarepair.variants.vartemplate import FIXED, VARIABLE, template_repair

FORMATS = ("url", "ipv6", "ipv4", "date", "time", "isbn")  # longest rows first
RATES = (0.1, 0.3, 0.5)
SEEDS = (1, 2, 3)
INNER_FOLDS = 5
TM_PARAMS = {"clauses": 2000, "maxlit": 32, "seed": 1}
PARAMS = {"cotm": TM_PARAMS, "logreg": {"C": 1.0}, "modal": {"alpha": 0.1}, "wb_counter": {}}
TM_HEAD = "softmax_k0.5"
assert set(FORMATS) == set(FIXED) | set(VARIABLE)


def dataset_key(t: dict) -> str:
    return "|".join(str(t[k]) for k in ("mode", "fmt", "level", "rate", "seed", "fold"))


def specs(formats=FORMATS, rates=RATES, seeds=SEEDS, modes=MODES, levels=LEVELS,
          folds=("A", "B")) -> list[dict]:
    return [{"mode": m, "fmt": f, "level": lv, "rate": r, "seed": s, "fold": fo}
            for f, m, lv, r, s, fo in itertools.product(formats, modes, levels, rates, seeds,
                                                        folds)]


def read_jsonl(path: Path) -> list[dict]:
    """Records of a JSONL file. A last line cut off by a killed process is removed."""
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines[-1]:  # no final newline: the last write did not finish
        lines[-1] = ""
        path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return [json.loads(line) for line in lines if line]


def _data(t: dict):
    ds = make_dataset(t["mode"], t["fmt"], t["level"], t["rate"], t["seed"], t["fold"])
    rows = list(ds.rows)
    return ds, rows, sorted(set("".join(rows))), inner_folds(len(rows))


def pool_path(pools: Path, t: dict, k: int) -> Path:
    return pools / (dataset_key(t).replace("|", "_") + f"_{k}.npz")


def run_fit(t: dict) -> dict:
    from datarepair.variants.tm_coalesced import Coalesced, save_pool

    size = []

    t0 = time.perf_counter()
    pools = Path(t["pools"])
    _, rows, alphabet, fold = _data(t)
    for k in range(INNER_FOLDS):
        path = pool_path(pools, t, k)
        if path.exists():
            continue
        sc = Coalesced(alphabet, **TM_PARAMS).fit([r for r, f in zip(rows, fold) if f != k])
        tmp = path.with_suffix(".tmp.npz")
        save_pool(sc.pool, tmp)
        os.replace(tmp, path)
        size.append(sc.size)
    return {**t, "model_size": size, "seconds": time.perf_counter() - t0}


def _scorer(t: dict, alphabet, train: list[str], k: int):
    if t["scorer"] != "cotm":
        sc = SCORERS[t["scorer"]](alphabet, **PARAMS[t["scorer"]]).fit(train)
        return phase3.Scored(sc, heads(sc.kind)["logp"])
    from datarepair.variants.tm_coalesced import load_pool, scorer_from_pool

    sc = scorer_from_pool(alphabet, TM_PARAMS, load_pool(pool_path(Path(t["pools"]), t, k)))
    return phase3.Scored(sc, heads("sums", sc.T)[TM_HEAD])


def run_repair(t: dict) -> dict:
    t0 = time.perf_counter()
    ds, rows, alphabet, fold = _data(t)
    template = template_repair(ds.fmt, rows)
    ceiling = template_repair(ds.fmt, rows, teach=list(ds.clean))  # oracle, evaluation only

    scored, members, cand_sets = [], [], [None] * len(rows)
    for k in range(INNER_FOLDS):
        train = [r for r, f in zip(rows, fold) if f != k]
        test = [i for i in range(len(rows)) if fold[i] == k]
        s = _scorer(t, alphabet, train, k)
        scored.append(s)
        members.append(test)
        for i, c in zip(test, phase3.candidates([rows[i] for i in test], s)):
            cand_sets[i] = c

    paths, first = [None] * len(rows), [None] * len(rows)
    b = {f"{c:g}": [None] * len(rows) for c in phase3.C_GRID}
    channels = []
    for k in range(INNER_FOLDS):
        test = members[k]
        channel = phase3.fit_channel([cand_sets[i] for i in range(len(rows)) if fold[i] != k],
                                     len(alphabet))
        channels.append(_describe(channel, alphabet))
        sub = [rows[i] for i in test]
        got = phase3.search_a(sub, scored[k], channel, first=[cand_sets[i] for i in test])
        for i, p in zip(test, got):
            paths[i] = p
            cands = cand_sets[i]
            first[i] = max(cands, key=lambda c: c.g + channel.w(c)).row if cands else rows[i]
        part = phase3.TemplateRepair(*[[getattr(template, a)[i] for i in test]
                                       for a in ("rows", "flagged", "filled")])
        for c in phase3.C_GRID:
            for i, out in zip(test, phase3.fill_b(sub, part, scored[k], c)):
                b[f"{c:g}"][i] = out

    recs = [{"id": ds.ids[i], "input": rows[i], "path": paths[i], "first": first[i],
             "b": {c: out[i] for c, out in b.items()}, "template": template.rows[i],
             "flagged": template.flagged[i], "ceiling": ceiling.rows[i]}
            for i in range(len(rows))]
    return {**{k: v for k, v in t.items() if k != "pools"}, "rows": recs, "channels": channels,
            "seconds": time.perf_counter() - t0}


def _describe(channel, alphabet) -> dict:
    def top(log_q):
        order = sorted(range(len(alphabet)), key=lambda i: (-log_q[i], i))[:5]
        return [[alphabet[i], round(float(2.718281828459045 ** log_q[i]), 4)] for i in order]

    return {"r_sub": channel.r_sub, "r_del": channel.r_del, "r_ins": channel.r_ins,
            "q_sub": top(channel.log_q_sub), "q_ins": top(channel.log_q_ins)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=("fit", "repair"))
    ap.add_argument("--scorers", nargs="+", choices=tuple(PARAMS), default=["cotm"])
    ap.add_argument("--formats", nargs="+", default=list(FORMATS))
    ap.add_argument("--rates", nargs="+", type=float, default=list(RATES))
    ap.add_argument("--seeds", nargs="+", type=int, default=list(SEEDS))
    ap.add_argument("--modes", nargs="+", default=list(MODES))
    ap.add_argument("--levels", nargs="+", default=list(LEVELS))
    ap.add_argument("--folds", nargs="+", default=["A", "B"])
    ap.add_argument("--procs", type=int, default=20)
    ap.add_argument("--out", type=Path, default=Path("results/phase3"))
    args = ap.parse_args()

    pools = args.out / "pools"
    pools.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    datasets = specs(args.formats, args.rates, args.seeds, args.modes, args.levels, args.folds)

    scorers = ["cotm"] if args.stage == "fit" else args.scorers
    with Pool(args.procs) as pool:
        for scorer in scorers:
            tasks = [{**d, "scorer": scorer, "pools": str(pools)} for d in datasets]
            out = args.out / (f"{args.stage}_{scorer}.jsonl")
            done = {dataset_key(r) for r in read_jsonl(out)} if out.exists() else set()
            todo = [t for t in tasks if dataset_key(t) not in done]
            print(f"{scorer} {args.stage}: {len(tasks)} tasks, {len(todo)} to run", flush=True)
            t0 = time.time()
            fn = run_fit if args.stage == "fit" else run_repair
            with out.open("a", encoding="utf-8", newline="\n") as fh:
                for n, res in enumerate(pool.imap_unordered(fn, todo), 1):
                    fh.write(json.dumps(res) + "\n")
                    fh.flush()
                    if n % 20 == 0 or n == len(todo):
                        print(f"{n}/{len(todo)} done, {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
