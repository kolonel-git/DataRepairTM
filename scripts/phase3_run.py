"""Run Phase 3 (docs/PHASE3_STUDY.md).

Stage `fit`: train the coalesced TM of each dataset's five inner folds and cache the clause pools.
Stage `repair`: per dataset and scorer, candidates, per-inner-fold damage model, pipeline A paths,
pipeline B outputs, the routed template and the clean-template ceiling (evaluation only).
With `--calib` (docs/CALIBRATION_STUDY.md) the repair stage rescales each scorer's probabilities,
skips pipeline B and writes repair_{scorer}_{variant}.jsonl; `--channel-from` borrows another
scorer's damage model.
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

import numpy as np
from variant_run import inner_folds

from datarepair.data import LEVELS
from datarepair.variants import calibration, phase3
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


def _scored_sets(t: dict, rows: list[str], alphabet, fold) -> tuple:
    """Per inner fold: its (calibrated) scorer and rows, candidate sets per row, (tau, eps).

    The calibration of inner fold k is fitted on the observed characters of the other folds'
    rows, each scored out of fold by its own model."""
    members = [[i for i in range(len(rows)) if fold[i] == k] for k in range(INNER_FOLDS)]
    base = [_scorer(t, alphabet, [r for r, f in zip(rows, fold) if f != k], k)
            for k in range(INNER_FOLDS)]
    variant = t.get("calib") or "M0"
    cals = [(1.0, 0.0)] * INNER_FOLDS
    if variant != "M0":
        logps, observed = [], []
        for s, test in zip(base, members):
            own = [rows[i] for i in test if rows[i]]
            s.add(own)
            index = s.scorer.enc.index
            logps.append([s[r] for r in own])
            observed.append([index[c] for r in own for c in r])
        for k in range(INNER_FOLDS):
            logp = np.concatenate([m for j in range(INNER_FOLDS) if j != k for m in logps[j]])
            obs = np.array([c for j in range(INNER_FOLDS) if j != k for c in observed[j]])
            cals[k] = calibration.fit(variant, logp, obs, len(alphabet))
    scored, cand_sets = [], [None] * len(rows)
    for k in range(INNER_FOLDS):
        s = base[k]
        if cals[k][0] != 1.0:
            s = phase3.Scored(s.scorer, calibration.head_with(s.head, cals[k][0]))
        scored.append(s)
        for i, c in zip(members[k], phase3.candidates([rows[i] for i in members[k]], s)):
            cand_sets[i] = c
    return scored, members, cand_sets, cals


def run_repair(t: dict) -> dict:
    t0 = time.perf_counter()
    ds, rows, alphabet, fold = _data(t)
    template = template_repair(ds.fmt, rows)
    ceiling = template_repair(ds.fmt, rows, teach=list(ds.clean))  # oracle, evaluation only
    calib, donor = t.get("calib"), t.get("channel_from")

    scored, members, cand_sets, cals = _scored_sets(t, rows, alphabet, fold)
    channel_sets = cand_sets
    if donor:
        channel_sets = _scored_sets({**t, "scorer": donor}, rows, alphabet, fold)[2]

    paths, first = [None] * len(rows), [None] * len(rows)
    first_g, surprisal = [None] * len(rows), [None] * len(rows)
    b = {} if calib else {f"{c:g}": [None] * len(rows) for c in phase3.C_GRID}
    channels = []
    for k in range(INNER_FOLDS):
        test = members[k]
        channel = phase3.fit_channel([channel_sets[i] for i in range(len(rows)) if fold[i] != k],
                                     len(alphabet))
        channels.append(_describe(channel, alphabet))
        sub = [rows[i] for i in test]
        got = phase3.search_a(sub, scored[k], channel, first=[cand_sets[i] for i in test])
        for i, p in zip(test, got):
            paths[i] = p
            cands = cand_sets[i]
            first[i] = max(cands, key=lambda c: c.g + channel.w(c)).row if cands else rows[i]
            if t.get("diag"):
                first_g[i] = max(cands, key=lambda c: c.g).row if cands else rows[i]
                surprisal[i] = [float(-v) for v in scored[k].obs(rows[i])] if rows[i] else []
        if calib:
            continue
        part = phase3.TemplateRepair(*[[getattr(template, a)[i] for i in test]
                                       for a in ("rows", "flagged", "filled")])
        for c in phase3.C_GRID:
            for i, out in zip(test, phase3.fill_b(sub, part, scored[k], c)):
                b[f"{c:g}"][i] = out

    recs = [{"id": ds.ids[i], "input": rows[i], "path": paths[i], "first": first[i],
             "b": {c: out[i] for c, out in b.items()}, "template": template.rows[i],
             "flagged": template.flagged[i], "ceiling": ceiling.rows[i]}
            for i in range(len(rows))]
    if t.get("diag"):
        for r, g, v in zip(recs, first_g, surprisal):
            r["first_g"], r["surprisal"] = g, v
    extra = {"taus": [c[0] for c in cals], "eps": [c[1] for c in cals]} if calib else {}
    return {**{k: v for k, v in t.items() if k not in ("pools", "diag")}, **extra, "rows": recs,
            "channels": channels, "seconds": time.perf_counter() - t0}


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
    ap.add_argument("--calib", nargs="+", choices=calibration.VARIANTS, default=[None])
    ap.add_argument("--channel-from", choices=("logreg",), default=None)
    ap.add_argument("--diag", action="store_true", help="store surprisals (calibration Stage 0)")
    ap.add_argument("--pools", type=Path, default=None, help="cached TM pools, default OUT/pools")
    args = ap.parse_args()
    if args.calib != [None] and (args.stage != "repair" or args.out == Path("results/phase3")):
        ap.error("--calib belongs to the repair stage and needs its own --out")
    if args.calib == [None] and (args.channel_from or args.diag):
        ap.error("--channel-from and --diag need --calib")

    pools = args.pools or args.out / "pools"
    args.out.mkdir(parents=True, exist_ok=True)
    if args.pools is None:
        pools.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    datasets = specs(args.formats, args.rates, args.seeds, args.modes, args.levels, args.folds)

    scorers = ["cotm"] if args.stage == "fit" else args.scorers
    with Pool(args.procs) as pool:
        for scorer, calib in itertools.product(scorers, args.calib):
            extra = {"scorer": scorer, "pools": str(pools)}
            name = f"{args.stage}_{scorer}"
            if calib:
                extra["calib"] = calib
                name += f"_{calib}"
                if args.channel_from:
                    extra["channel_from"] = args.channel_from
                    name += f"_from-{args.channel_from}"
                if args.diag:
                    extra["diag"] = True
            tasks = [{**d, **extra} for d in datasets]
            out = args.out / f"{name}.jsonl"
            done = {dataset_key(r) for r in read_jsonl(out)} if out.exists() else set()
            todo = [t for t in tasks if dataset_key(t) not in done]
            print(f"{name}: {len(tasks)} tasks, {len(todo)} to run", flush=True)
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
