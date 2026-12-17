"""Selection, sanity gate and the pre-registered verdict of Phase 3 (docs/PHASE3_STUDY.md).

Usage: phase3_report.py --gate-only            comparator records only, run before any TM fit
       phase3_report.py                        the full report, run once
`--rates 0.3` is only for the compute cut declared in the design.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import sys
from collections import defaultdict
from functools import cache
from pathlib import Path

from phase3_run import RATES, dataset_key, read_jsonl, specs

from datarepair import stats
from datarepair.data import LEVELS
from datarepair.formats import is_valid
from datarepair.metrics import edit_distance, pooled_scores, row_outcomes
from datarepair.selection import DEV_DAMAGE_LIMIT, select
from datarepair.variants import phase3
from datarepair.variants.datasets import MODES, make_dataset
from datarepair.variants.vartemplate import FIXED, VARIABLE

FOLDS = ("A", "B")
OTHER = {"A": "B", "B": "A"}
COUNTING = ("logreg", "wb_counter", "modal")
TM = "cotm"
PIPES = ("A", "A+T", "B")
TEMPLATE = "template"


@cache
def _dataset(mode, fmt, level, rate, seed, fold):
    return make_dataset(mode, fmt, level, rate, seed, fold)


def names(scorer: str, pipes=PIPES) -> list[str]:
    out = []
    for pipe in pipes:
        grid = phase3.C_GRID if pipe == "B" else phase3.T_GRID
        out += [f"{scorer}|{pipe}|{p:g}" for p in grid]
    return out


def rank(name: str) -> tuple:
    """Total order for ties: the more conservative system comes first."""
    if name == TEMPLATE:
        return (0, 0.0, "")
    scorer, pipe, param = name.split("|")
    v = float(param)
    return {"B": (1, v), "A+T": (2, -v), "A": (3, -v)}[pipe] + (scorer,)


def outputs(rec: dict, pipe: str, param: float) -> list[str]:
    rows = rec["rows"]
    if pipe == "B":
        return [r["b"][f"{param:g}"] for r in rows]
    out = [phase3.apply_a(r["input"], r["path"], param) for r in rows]
    if pipe == "A+T":
        return [o if r["flagged"] else r["input"] for o, r in zip(out, rows)]
    return out


def build_systems(records: list[dict], with_template: bool = True) -> dict[str, list[dict]]:
    """Outcome records per system from the repair records of the given scorers."""
    systems: dict[str, list[dict]] = defaultdict(list)
    seen_template: set[str] = set()
    for rec in records:
        t = {k: rec[k] for k in ("mode", "fmt", "level", "rate", "seed", "fold")}
        ds = _dataset(*t.values())
        if [r["id"] for r in rec["rows"]] != list(ds.ids) or [
                r["input"] for r in rec["rows"]] != list(ds.rows):
            raise ValueError(f"record does not match its dataset: {dataset_key(t)}")

        def add(name, out, ds=ds, mode=t["mode"]):
            for r in row_outcomes(ds, out):
                r["mode"] = mode
                systems[name].append(r)

        for name in names(rec["scorer"]):
            _, pipe, param = name.split("|")
            add(name, outputs(rec, pipe, float(param)))
        key = dataset_key(t)
        if with_template and key not in seen_template:
            seen_template.add(key)
            add(TEMPLATE, [r["template"] for r in rec["rows"]])
    return dict(systems)


def load_records(folder: Path, scorers, rates) -> list[dict]:
    """Repair records; every registered dataset must be present exactly once per scorer."""
    want = {dataset_key(d) for d in specs(rates=rates)}
    out = []
    for s in scorers:
        have = {}
        for rec in read_jsonl(folder / f"repair_{s}.jsonl"):
            if rec["scorer"] != s:
                raise ValueError(f"{rec['scorer']} record in the {s} file")
            if rec["rate"] in rates:
                have.setdefault(dataset_key(rec), rec)
        if set(have) != want:
            raise ValueError(f"{s}: {len(want - set(have))} datasets missing, "
                             f"{len(set(have) - want)} unregistered")
        out += [have[k] for k in sorted(have)]
    return out


# ------------------------------------------------------------------ selection


def keep(records: list[dict], **where) -> list[dict]:
    return [r for r in records if all(r[k] == v for k, v in where.items())]


def choose(systems: dict, pool: list[str], fold: str) -> str:
    """Selection on one dev fold among `pool` (selection.select, which checks the fold)."""
    dev = {n: keep(systems[n], fold=fold) for n in pool}
    best, _ = select(dev, {n: rank(n) for n in pool}, fold)
    return best


def crossed(systems: dict, choice: dict[str, str]) -> list[dict]:
    """The system chosen on fold f, scored on the other fold."""
    return [r for f in FOLDS for r in keep(systems[choice[f]], fold=OTHER[f])]


def on_dev(systems: dict, choice: dict[str, str], mode: str) -> list[dict]:
    return [r for f in FOLDS for r in keep(systems[choice[f]], fold=f, mode=mode)]


def reference_pool() -> list[str]:
    return [TEMPLATE] + [n for s in COUNTING for n in names(s)]


def gate(systems: dict) -> dict:
    """Gate S, per dev fold: which pipelines have a counting scorer near the reference.

    Each fold's gate reads that fold only, so a TM choice never depends on the fold it is
    scored on."""
    reference = {f: choose(systems, reference_pool(), f) for f in FOLDS}
    ref = {f: pooled_scores(keep(systems[reference[f]], fold=f, mode="db")) for f in FOLDS}
    pipes = {}
    for pipe in PIPES:
        best, got, ok = {}, {}, {}
        for f in FOLDS:
            per = [choose(systems, names(s, (pipe,)), f) for s in COUNTING]
            best[f] = choose(systems, per, f)
            got[f] = pooled_scores(keep(systems[best[f]], fold=f, mode="db"))
            ok[f] = (got[f]["damage_rate"] <= max(DEV_DAMAGE_LIMIT, ref[f]["damage_rate"])
                     and got[f]["repair_exact"] >= ref[f]["repair_exact"] - 0.05)
        pipes[pipe] = {"best": best, "scores": got, "fold_pass": ok, "passes": all(ok.values())}
    return {"reference": reference, "ref": ref, "pipes": pipes,
            "passing": {f: [p for p in PIPES if pipes[p]["fold_pass"][f]] for f in FOLDS}}


# ------------------------------------------------------------------ verdict


def compare(method: list[dict], reference: list[dict], n_boot: int = 10_000) -> dict:
    """Per level: non-inferiority, superiority and the method's damage bound."""
    out = {}
    for level in LEVELS:
        m, r = keep(method, level=level), keep(reference, level=level)
        ni = stats.noninferiority(m, r, n_boot=n_boot)
        sup = stats.noninferiority(m, r, margin=0.0, alpha=0.025, n_boot=n_boot)
        dmg = stats.damage_bound(m, n_boot=n_boot)
        out[level] = {**ni, "lower95two": sup["lower"], "superior": sup["lower"] > 0,
                      "damage": dmg, "floor": pooled_scores(r)["repair_exact"] < 0.05}
    return out


def label(levels: dict) -> str:
    """The pre-registered label from the three levels."""
    if not all(v["damage"]["passes"] for v in levels.values()):
        return "Fail (damage)"
    if not all(v["noninferior"] for v in levels.values()):
        return "Fail (inferior)"
    name = "Superior" if all(v["superior"] for v in levels.values()) else "Match"
    floor = [lv for lv, v in levels.items() if v["floor"]]
    return name + (f", floor at {', '.join(floor)}" if floor else "")


# ------------------------------------------------------------------ tables


def table(head: list[str], rows: list[list]) -> None:
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in rows:
        print("| " + " | ".join(str(v) for v in r) + " |")
    print()


def f3(x: float) -> str:
    return f"{x:.3f}"


def level_table(levels: dict) -> None:
    table(["level", "method", "reference", "diff", "one-sided 95% lower", "two-sided 95% lower",
           "damage", "damage upper", "damage ok"],
          [[lv, f3(v["method"]), f3(v["reference"]), f"{v['diff']:+.3f}", f"{v['lower']:+.3f}",
            f"{v['lower95two']:+.3f}", f3(v["damage"]["damage"]),
            f3(max(v["damage"]["upper_bootstrap"], v["damage"]["upper_clopper_pearson"])),
            "yes" if v["damage"]["passes"] else "no"] for lv, v in levels.items()])


def describe(recs: list[dict]) -> list[str]:
    s = pooled_scores(recs)
    bad = [r for r in recs if r["corrupted"]]
    reduction = sum(edit_distance(r["input"], r["original"])
                    - edit_distance(r["output"], r["original"]) for r in bad) / len(bad)
    valid = sum(is_valid(r["fmt"], r["output"]) for r in bad) / len(bad)
    acc = sum(r["correct"] for r in recs) / len(recs)
    return [f3(s["repair_exact"]), f3(s["damage_rate"]), f3(s["detect_f1"]), f3(s["locate_f1"]),
            f3(acc), f3(valid), f"{reduction:+.3f}"]


DESCRIBE_HEAD = ["repair_exact", "damage", "detect F1", "locate F1", "row acc.", "valid (bad)",
                 "edit reduction"]


def report_gate(systems: dict) -> dict:
    g = gate(systems)
    print("## Gate S (comparators only, DB, each dev fold on its own)\n")
    for f in FOLDS:
        r = g["ref"][f]
        print(f"Fold {f}: reference `{g['reference'][f]}`, dev repair_exact "
              f"{r['repair_exact']:.3f}, damage {r['damage_rate']:.3f}.\n")
    table(["pipeline", "dev fold", "best counting", "dev repair_exact", "dev damage", "passes"],
          [[p, f, v["best"][f], f3(v["scores"][f]["repair_exact"]),
            f3(v["scores"][f]["damage_rate"]), "yes" if v["fold_pass"][f] else "no"]
           for p, v in g["pipes"].items() for f in FOLDS])
    return g


def first_step_table(records: list[dict]) -> None:
    hit = defaultdict(lambda: [0, 0])
    for rec in records:
        if rec["mode"] != "db":
            continue
        ds = _dataset(*(rec[k] for k in ("mode", "fmt", "level", "rate", "seed", "fold")))
        for r, clean in zip(rec["rows"], ds.clean):
            if r["input"] != clean:
                h = hit[(rec["scorer"], rec["fmt"])]
                h[0] += r["first"] == clean
                h[1] += 1
    scorers = sorted({k[0] for k in hit})
    fmts = sorted({k[1] for k in hit})
    print("## Diagnostic: original equals the best first-step candidate (corrupted DB rows)\n")
    table(["scorer", *fmts],
          [[s, *(f3(hit[(s, f)][0] / hit[(s, f)][1]) for f in fmts)] for s in scorers])


def report(records: list[dict], n_boot: int = 10_000) -> str:
    comparators = [r for r in records if r["scorer"] != TM]
    systems = build_systems(comparators)
    g = report_gate(systems)
    if not all(g["passing"].values()):  # a fold without any passing pipeline stops the study
        print("**Outcome: Fail (gate)**")
        return "Fail (gate)"
    tm_records = [r for r in records if r["scorer"] == TM]
    systems.update(build_systems(tm_records, with_template=False))
    choice = {f: choose(systems, names(TM, g["passing"][f]), f) for f in FOLDS}
    ref = g["reference"]
    method, reference = crossed(systems, choice), crossed(systems, ref)

    primary = compare(keep(method, mode="db"), keep(reference, mode="db"), n_boot)
    outcome = label(primary)
    print("## Primary: TM system against the reference (DB, test folds)\n")
    print(f"TM chosen on A: `{choice['A']}`, on B: `{choice['B']}`. Reference: "
          f"`{ref['A']}`, `{ref['B']}`.\n")
    level_table(primary)
    print(f"**Outcome: {outcome}**\n")

    hard = compare(keep(method, mode="hard"), keep(reference, mode="hard"), n_boot)
    print(f"## Secondary 1: hard mode (label: {label(hard)})\n")
    level_table(hard)
    lengths = []
    for who, recs in (("TM", method), ("reference", reference)):
        bad = [r for r in keep(recs, mode="hard") if r["corrupted"]]
        for name, same in (("length kept", True), ("length changed", False)):
            sub = [r for r in bad if (len(r["input"]) == len(r["original"])) == same]
            lengths.append([who, name, len(sub),
                            f3(sum(r["correct"] for r in sub) / len(sub)) if sub else "-"])
    table(["system", "mutants", "n", "repair_exact"], lengths)

    print("## Secondary 2: ROADMAP literal exit, TM against the routed template\n")
    for mode in MODES:
        print(f"### {mode}\n")
        level_table(compare(keep(method, mode=mode), keep(systems[TEMPLATE], mode=mode), n_boot))

    print("## Secondary 3: same pipeline, only the scorer differs (DB)\n")
    for s in COUNTING:
        same = {f: choose(systems, names(s, (choice[f].split("|")[1],)), f) for f in FOLDS}
        print(f"### {s} ({same['A']}, {same['B']})\n")
        level_table(compare(keep(method, mode="db"), keep(crossed(systems, same), mode="db"),
                            n_boot))

    first_step_table(records)

    print("## Selected systems on the test folds, all formats\n")
    reported = {"TM": method, "reference": reference,
                "template": systems[TEMPLATE]}
    for mode in MODES:
        print(f"### {mode}\n")
        table(["system", *DESCRIBE_HEAD],
              [[n, *describe(keep(r, mode=mode))] for n, r in reported.items()])
    print("## Per format (DB and hard; not powered)\n")
    ceiling = ceiling_outcomes(comparators)
    for mode in MODES:
        fmts = sorted({r["fmt"] for r in method})
        print(f"### {mode}: repair_exact / damage\n")
        rows = []
        for n, recs in (*reported.items(), ("clean-template ceiling", ceiling)):
            cells = []
            for fmt in fmts:
                s = pooled_scores(keep(recs, mode=mode, fmt=fmt))
                cells.append(f"{s['repair_exact']:.3f} / {s['damage_rate']:.3f}")
            rows.append([n, *cells])
        table(["system", *fmts], rows)

    print("## Dev folds, all systems (formulations compared here only)\n")
    for mode in MODES:
        print(f"### {mode}: repair_exact / damage, pooled over both dev folds\n")
        rows = []
        for n in sorted(systems, key=rank):
            cells = []
            for lv in LEVELS:
                s = pooled_scores(keep(systems[n], mode=mode, level=lv))
                cells.append(f"{s['repair_exact']:.3f} / {s['damage_rate']:.3f}")
            rows.append([n, *cells])
        table(["system", *LEVELS], rows)

    group_tables(reported)
    attribution(records, choice, "TM")
    attribution(records, ref, "reference")
    channel_table(records)
    print("## Cost (CPU seconds of the repair stage per dataset)\n")
    cost = defaultdict(list)
    for r in records:
        cost[(r["scorer"], r["fmt"])].append(r["seconds"])
    table(["scorer", "format", "mean s"],
          [[s, f, f"{sum(v) / len(v):.1f}"] for (s, f), v in sorted(cost.items())])
    return outcome


def ceiling_outcomes(records: list[dict]) -> list[dict]:
    """Clean-template ceiling (evaluation only; never part of any selection pool)."""
    out, seen = [], set()
    for rec in records:
        key = dataset_key(rec)
        if key in seen:
            continue
        seen.add(key)
        ds = _dataset(*(rec[k] for k in ("mode", "fmt", "level", "rate", "seed", "fold")))
        for r in row_outcomes(ds, [x["ceiling"] for x in rec["rows"]]):
            r["mode"] = rec["mode"]
            out.append(r)
    return out


def group_tables(reported: dict) -> None:
    """Fixed and variable width groups, and the isbn substitution negative control."""
    print("## Per format group\n")
    for mode in MODES:
        print(f"### {mode}\n")
        rows = []
        for name, recs in reported.items():
            for group, fmts in (("fixed", FIXED), ("variable", VARIABLE)):
                sub = [r for r in recs if r["mode"] == mode and r["fmt"] in fmts]
                if sub:
                    rows.append([name, group, *describe(sub)])
        table(["system", "group", *DESCRIBE_HEAD], rows)
    print("## Negative control: hard-mode isbn rows with one substituted digit\n")
    rows = []
    for name, recs in reported.items():
        sub = [r for r in keep(recs, mode="hard", fmt="isbn")
               if r["corrupted"] and len(r["input"]) == len(r["original"])
               and sum(a != b for a, b in zip(r["input"], r["original"])) == 1
               and all(a.isdigit() and b.isdigit()
                       for a, b in zip(r["input"], r["original"]) if a != b)]
        rows.append([name, len(sub),
                     f3(sum(r["correct"] for r in sub) / len(sub)) if sub else "-"])
    table(["system", "mutants", "repair_exact"], rows)


def attribution(records: list[dict], choice: dict, who: str) -> None:
    """For B systems: corrupted rows where the scorer changed the template's output."""
    rows = []
    for f in FOLDS:
        if choice[f] == TEMPLATE:
            continue
        scorer, pipe, param = choice[f].split("|")
        if pipe != "B":
            continue
        n = changed = 0
        for rec in records:
            if rec["scorer"] != scorer or rec["fold"] != OTHER[f]:
                continue
            ds = _dataset(*(rec[k] for k in ("mode", "fmt", "level", "rate", "seed", "fold")))
            for r, clean in zip(rec["rows"], ds.clean):
                if r["input"] != clean:
                    n += 1
                    changed += r["b"][f"{float(param):g}"] != r["template"]
        rows.append([choice[f], OTHER[f], n, f3(changed / n)])
    if rows:
        print(f"## Attribution ({who}): corrupted rows where the scorer changed the template\n")
        table(["system", "scored fold", "corrupted rows", "share changed"], rows)


def channel_table(records: list[dict]) -> None:
    agg = defaultdict(lambda: {"r_sub": [], "r_del": [], "r_ins": [],
                               "q_sub": defaultdict(float), "q_ins": defaultdict(float)})
    for rec in records:
        a = agg[(rec["scorer"], rec["mode"], rec["fmt"])]
        for ch in rec["channels"]:
            for k in ("r_sub", "r_del", "r_ins"):
                a[k].append(ch[k])
            for k in ("q_sub", "q_ins"):
                for c, p in ch[k]:
                    a[k][c] += p
    print("## Learned damage model (TM)\n")
    rows = []
    for (s, mode, fmt), a in sorted(agg.items()):
        if s != TM:
            continue
        tops = []
        for k in ("q_sub", "q_ins"):
            best = sorted(a[k].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            tops.append(" ".join(f"`{c}`" for c, _ in best).replace("|", "\\|"))
        rows.append([mode, fmt, *(f3(sum(a[k]) / len(a[k])) for k in ("r_sub", "r_ins", "r_del")),
                     *tops])
    table(["mode", "format", "substitution", "inserted char", "deleted char",
           "top substituted-in", "top inserted"], rows)


def fit_table(folder: Path) -> None:
    """TM fit cost and model size from the fit stage."""
    path = folder / f"fit_{TM}.jsonl"
    if not path.exists():
        return
    agg = defaultdict(lambda: [[], []])
    for r in read_jsonl(path):
        agg[r["fmt"]][0].append(r["seconds"])
        agg[r["fmt"]][1] += r.get("model_size", [])
    print("## TM fit stage\n")
    table(["format", "fit s per dataset (5 folds)", "model size (literals)"],
          [[f, f"{sum(a) / len(a):.1f}", f"{sum(b) / len(b):.0f}" if b else "-"]
           for f, (a, b) in sorted(agg.items())])


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder", type=Path, default=Path("results/phase3"))
    ap.add_argument("--gate-only", action="store_true")
    ap.add_argument("--rates", nargs="+", type=float, default=list(RATES))
    args = ap.parse_args(argv)
    records = load_records(args.folder, COUNTING, args.rates)
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        if args.gate_only:
            report_gate(build_systems(records))
            first_step_table(records)
        else:
            tm_file = args.folder / f"repair_{TM}.jsonl"
            if tm_file.exists():
                records += load_records(args.folder, (TM,), args.rates)
            report(records)
            fit_table(args.folder)
    name = "gate.md" if args.gate_only else "report.md"
    (args.folder / name).write_text(text.getvalue(), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text.getvalue())


if __name__ == "__main__":
    main()
