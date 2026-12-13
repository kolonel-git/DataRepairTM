"""Gates and verdict of the fresh-format scorer test (docs/FRESH_FORMAT_STUDY.md). Prints Markdown.

Usage: fresh_report.py g0 FILE...                        context gate and comparator selection
       fresh_report.py g1 FILE... [--tm-seeds 1 2 3]     the pre-registered verdict

All selection is per (format, dev fold); the choice made on one fold is scored on the other.
`--tm-seeds 1` is only for the compute fallback declared in the design.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

from datarepair.variants.analysis import (
    FOLDS,
    OTHER,
    bootstrap_ci,
    cluster,
    ece,
    g1_records,
    g1_select,
    load,
    paired,
)
from datarepair.variants.fresh import FRESH_FORMATS
from datarepair.variants.scorers import FRESH_KAPPAS

COMPARATORS = ("modal", "wb_counter", "logreg")
CONTEXT = ("wb_counter", "logreg")
TM = "cotm_e60"
CONFIGS = {"modal": {"alpha0.1", "alpha1"}, "wb_counter": {"default"},
           "logreg": {"C0.1", "C1", "C10"}}
TM_CONFIG = "clauses2000_epochs60_maxlit32"
DATASETS = {(lv, s, f) for lv in ("single", "double", "triple") for s in (1, 2, 3) for f in FOLDS}
TM_HEADS = {f"softmax_k{k:g}" for k in FRESH_KAPPAS}


def prepare(tasks: list[dict]) -> list[dict]:
    """TM records: drop the Helin head and pool seeds by stripping the seed from the config."""
    out = []
    for t in tasks:
        if t["fmt"] not in FRESH_FORMATS or t["mode"] != "hard" or t["rate"] != 0.3:
            raise ValueError(f"record outside the registered design: {t['fmt']} {t['mode']}")
        if (t["level"], t["seed"], t["fold"]) not in DATASETS:
            raise ValueError(f"unregistered dataset: {t['level']} {t['seed']} {t['fold']}")
        if t["scorer"] == TM:
            m = re.fullmatch(r"(.*)_seed(\d+)", t["config"])
            heads = {k: v for k, v in t["heads"].items() if k.startswith("softmax_")}
            if set(heads) != TM_HEADS:
                raise ValueError(f"TM record lacks the registered kappa grid: {sorted(heads)}")
            t = {**t, "config": m[1], "tm_seed": int(m[2]), "heads": heads}
        out.append(t)
    return out


def require_complete(tasks: list[dict], fmt: str, tm_seeds: tuple[int, ...]) -> None:
    """Every registered (configuration, dataset) must be present for the format."""
    have = defaultdict(set)
    for t in tasks:
        if t["fmt"] == fmt:
            have[(t["scorer"], t["config"], t.get("tm_seed"))].add(
                (t["level"], t["seed"], t["fold"]))
    want = [(s, c, None) for s, cs in CONFIGS.items() for c in cs]
    want += [(TM, TM_CONFIG, sd) for sd in tm_seeds]
    for key in want:
        missing = DATASETS - have[key]
        if missing:
            raise ValueError(f"{fmt}: {key} lacks {len(missing)} of {len(DATASETS)} datasets")


def dev_loss(tasks: list[dict], scorer: str, choice: tuple[str, str], fold: str) -> float:
    config, head = choice
    rows = [r for t in tasks
            if t["scorer"] == scorer and t["fold"] == fold and t["config"] == config
            for r in t["heads"][head]["rows"]]
    return sum(r["ll"] for r in rows) / sum(r["n"] for r in rows)


def select_format(tasks: list[dict], scorers) -> tuple[dict, dict]:
    """Per scorer the (config, head) chosen on each dev fold, and its dev log-loss."""
    choice = {s: g1_select(tasks, s) for s in scorers}
    dev = {s: {f: dev_loss(tasks, s, choice[s][f], f) for f in FOLDS} for s in scorers}
    return choice, dev


def crossed(tasks: list[dict], choice: dict, pick: dict[str, str]) -> list[dict]:
    """Test records of the scorer picked on dev fold f, scored on the other fold."""
    out = []
    for f in FOLDS:
        s = pick[f]
        out += [r for r in g1_records(tasks, s, choice[s]) if r["fold"] == OTHER[f]]
    return out


def lowest(dev: dict, scorers) -> dict[str, str]:
    return {f: min(scorers, key=lambda s: (dev[s][f], scorers.index(s))) for f in FOLDS}


def g0(tasks: list[dict], fmt: str) -> dict:
    """Context gain: best context comparator (on dev) minus modal."""
    ts = [t for t in tasks if t["fmt"] == fmt and t["scorer"] in COMPARATORS]
    choice, dev = select_format(ts, COMPARATORS)
    context = lowest(dev, CONTEXT)
    ci = paired(cluster(crossed(ts, choice, context)),
                cluster(crossed(ts, choice, dict.fromkeys(FOLDS, "modal"))))
    return {"choice": choice, "dev": dev, "context": context,
            "best": lowest(dev, COMPARATORS), "ci": ci, "eligible": ci[2] < 0}


def verdict(lo: float, hi: float) -> str:
    return "better" if hi < 0 else ("worse" if lo > 0 else "tie")


def outcome(verdicts: list[str]) -> str:
    """The pre-registered label from the per-format verdicts of the eligible formats."""
    if not verdicts:
        return "Not testable"
    if "worse" in verdicts:
        return "Fail"
    return "Pass" if all(v == "better" for v in verdicts) else "Inconclusive"


def fmt_ci(ci) -> str:
    return f"{ci[0]:+.3f} [{ci[1]:+.3f}, {ci[2]:+.3f}] n={ci[3]}"


def mean(values: dict) -> float:
    return sum(values.values()) / len(values)


def report_g0(tasks: list[dict]) -> dict:
    for fmt in FRESH_FORMATS:
        require_complete(tasks, fmt, ())
    res = {fmt: g0(tasks, fmt) for fmt in FRESH_FORMATS}
    print("## Comparator selection (per format and dev fold)\n")
    print("| format | dev fold | scorer | config | dev log-loss |\n|---|---|---|---|---|")
    for fmt, r in res.items():
        for f in FOLDS:
            for s in COMPARATORS:
                mark = " (best)" if r["best"][f] == s else ""
                print(f"| {fmt} | {f} | {s}{mark} | {r['choice'][s][f][0]} "
                      f"| {r['dev'][s][f]:.4f} |")
    print("\n## G0: context gain (best context comparator minus modal, test log-loss)\n")
    print("| format | context comparator (A, B) | difference [95% CI] | eligible |")
    print("|---|---|---|---|")
    for fmt, r in res.items():
        print(f"| {fmt} | {r['context']['A']}, {r['context']['B']} | {fmt_ci(r['ci'])} "
              f"| {'yes' if r['eligible'] else 'no'} |")
    return res


def analyse_tm(tasks: list[dict], fmt: str, gate: dict) -> dict:
    ts = [t for t in tasks if t["fmt"] == fmt]
    tm = [t for t in ts if t["scorer"] == TM]
    choice = dict(gate["choice"])
    choice[TM] = g1_select(tm, TM)
    recs = crossed(ts, choice, dict.fromkeys(FOLDS, TM))
    ref = crossed(ts, choice, gate["best"])
    ci = paired(cluster(recs), cluster(ref))
    return {"tasks": ts, "tm": tm, "choice": choice, "recs": recs, "ref": ref, "ci": ci,
            "verdict": verdict(ci[1], ci[2])}


def report_g1(tasks: list[dict], tm_seeds: tuple[int, ...]) -> str:
    gates = report_g0(tasks)
    eligible = [f for f in FRESH_FORMATS if gates[f]["eligible"]]
    res = {}
    for fmt in eligible:
        require_complete(tasks, fmt, tm_seeds)
        used = [t for t in tasks if t["scorer"] != TM or t["tm_seed"] in tm_seeds]
        res[fmt] = analyse_tm(used, fmt, gates[fmt])
    label = outcome([r["verdict"] for r in res.values()])

    print(f"\n## G1: TM (seeds {', '.join(map(str, tm_seeds))}) minus best comparator\n")
    print("| format | kappa head (A, B) | difference [95% CI] | verdict | 97.5% CI |")
    print("|---|---|---|---|---|")
    for fmt, r in res.items():
        c = r["choice"][TM]
        wide = paired(cluster(r["recs"]), cluster(r["ref"]), alpha=0.025)
        print(f"| {fmt} | {c['A'][1]}, {c['B'][1]} | {fmt_ci(r['ci'])} | {r['verdict']} "
              f"| {fmt_ci(wide)} |")
    print(f"\n**Outcome: {label}**")
    if res:
        secondary(res, tm_seeds)
    return label


def secondary(res: dict, tm_seeds: tuple[int, ...]) -> None:
    """Descriptive tables; none of them can change the outcome."""
    recs = [r for x in res.values() for r in x["recs"]]
    ref = [r for x in res.values() for r in x["ref"]]
    print("\n## Secondary (descriptive)\n")
    print(f"Pooled log-loss, TM minus best: {fmt_ci(paired(cluster(recs), cluster(ref)))}\n")
    print("| format | scorer | log-loss | top-1 | ECE | TM minus scorer [95% CI] |")
    print("|---|---|---|---|---|---|")
    for fmt, x in res.items():
        for s in (TM, *COMPARATORS):
            rs = crossed(x["tasks"], x["choice"], dict.fromkeys(FOLDS, s))
            diff = "-" if s == TM else fmt_ci(paired(cluster(x["recs"]), cluster(rs)))
            print(f"| {fmt} | {s} | {mean(cluster(rs)):.4f} | {mean(cluster(rs, 'top1')):.4f} "
                  f"| {ece(x['tasks'], s, x['choice'][s]):.3f} | {diff} |")

    print("\n## By character type (TM minus best, log-loss)\n")
    print("| format | digit | letter | other |\n|---|---|---|---|")
    for fmt, x in res.items():
        cells = []
        for ct in ("digit", "letter", "other"):
            a = cluster(x["recs"], f"ll_{ct}", f"n_{ct}")
            b = cluster(x["ref"], f"ll_{ct}", f"n_{ct}")
            k = a.keys() & b.keys()
            cells.append(fmt_ci(bootstrap_ci({i: a[i] - b[i] for i in k})) if k else "-")
        print(f"| {fmt} | " + " | ".join(cells) + " |")

    print("\n## Per TM seed (cannot change the outcome; kappa chosen on the pooled seeds)\n")
    print("| format | TM seed | log-loss | TM minus best [95% CI] |\n|---|---|---|---|")
    for fmt, x in res.items():
        for sd in tm_seeds:
            one = [t for t in x["tm"] if t["tm_seed"] == sd]
            rs = crossed(one, x["choice"], dict.fromkeys(FOLDS, TM))
            d = paired(cluster(rs), cluster(x["ref"]))
            print(f"| {fmt} | {sd} | {mean(cluster(rs)):.4f} | {fmt_ci(d)} |")

    print("\n## Cost (fit seconds per dataset, 5 inner folds)\n")
    print("| format | scorer | config | fit s | model size |\n|---|---|---|---|---|")
    agg = defaultdict(list)
    for x in res.values():
        for t in x["tasks"]:
            agg[(t["fmt"], t["scorer"], t["config"])].append(t)
    for (fmt, s, c), ts in sorted(agg.items()):
        sizes = [t["model_size"] for t in ts if t.get("model_size") is not None]
        size = f"{sum(sizes) / len(sizes):.0f}" if sizes else "-"
        print(f"| {fmt} | {s} | {c} | {sum(t['fit_seconds'] for t in ts) / len(ts):.1f} "
              f"| {size} |")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stage", choices=("g0", "g1"))
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--tm-seeds", nargs="+", type=int, default=[1, 2, 3], choices=(1, 2, 3))
    args = ap.parse_args(argv)
    tasks = prepare(load(args.files))
    if args.stage == "g0":
        report_g0(tasks)
    else:
        report_g1(tasks, tuple(args.tm_seeds))


if __name__ == "__main__":
    main(sys.argv[1:])
