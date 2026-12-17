"""Gates and report of the calibration test (docs/CALIBRATION_STUDY.md). Exploratory.

Usage: calib_report.py --code-check  M0 subset records against Phase 3, run before any other
                                   variant. On a failure delete the output folder entirely.
       calib_report.py --stage0     mechanism check on the dev subset, writes stage0.md
       calib_report.py --dev-only   full dev selection and stop rule S1, writes dev.md
       calib_report.py --stage2     cross-fitted comparison; only after the owner's approval
"""

from __future__ import annotations

import argparse
import contextlib
import io
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import phase3_report as p3
from phase3_run import dataset_key, read_jsonl, specs

from datarepair.data import LEVELS
from datarepair.metrics import edit_positions, pooled_scores, row_outcomes
from datarepair.selection import DEV_DAMAGE_LIMIT
from datarepair.variants import phase3
from datarepair.variants.datasets import MODES

FOLDS, OTHER, COUNTING, TM = p3.FOLDS, p3.OTHER, p3.COUNTING, p3.TM
SCORERS = (TM, *COUNTING)
CALIBRATED = ("M1", "M2")
PIPES_A = ("A", "A+T")
PHASE3_REFERENCE = "wb_counter|A+T|1"
SUBSET = {"rates": (0.3,), "seeds": (1, 2, 3), "modes": ("db",), "levels": ("single",)}


# ------------------------------------------------------------------ records and systems


def load(folder: Path, name: str, want: set[str]) -> list[dict]:
    """Records of repair_{name}.jsonl for exactly the datasets in `want`."""
    have = {}
    for rec in read_jsonl(folder / f"repair_{name}.jsonl"):
        key = dataset_key(rec)
        if key in want:
            have.setdefault(key, rec)
    scorer, *rest = name.rsplit("_from-", 1)[0].split("_")
    if scorer == "wb":
        scorer, rest = "wb_counter", rest[1:]
    donor = name.split("_from-")[1] if "_from-" in name else None
    for rec in have.values():
        got = (rec["scorer"], rec.get("calib"), rec.get("channel_from"))
        if got != (scorer, rest[0] if rest else None, donor):  # Phase 3 records have no variant
            raise ValueError(f"{name}: record of another run ({dataset_key(rec)})")
    if set(have) != want:
        raise ValueError(f"{name}: {len(want - set(have))} datasets missing")
    return [have[k] for k in sorted(have)]


def rank(name: str) -> tuple:
    """Ties: template; B by c; A+T by t descending; A by t descending; M0, M1, M2; scorer."""
    if name == p3.TEMPLATE:
        return (0, 0.0, "M0", "")
    scorer, pipe, param, *cal = name.split("|")
    v = float(param)
    group = {"B": (1, v), "A+T": (2, -v), "A": (3, -v)}[pipe]
    return (*group, cal[0] if cal else "M0", scorer)


def names(scorer: str, pipes=p3.PIPES, cals=("M0", *CALIBRATED)) -> list[str]:
    """System names of a scorer. M0 names are Phase 3's; B exists under M0 only."""
    out = []
    for cal in cals:
        use = [p for p in pipes if cal == "M0" or p in PIPES_A]
        out += [n if cal == "M0" else f"{n}|{cal}" for n in p3.names(scorer, use)]
    return out


def add_calibrated(systems: dict, records: list[dict]) -> None:
    """Outcome records of the A and A+T systems of calibrated repair records."""
    for rec in records:
        t = {k: rec[k] for k in ("mode", "fmt", "level", "rate", "seed", "fold")}
        ds = p3._dataset(*t.values())
        if [r["input"] for r in rec["rows"]] != list(ds.rows) or [
                r["id"] for r in rec["rows"]] != list(ds.ids):
            raise ValueError(f"record does not match its dataset: {dataset_key(t)}")
        for base in p3.names(rec["scorer"], PIPES_A):
            _, pipe, param = base.split("|")
            for r in row_outcomes(ds, p3.outputs(rec, pipe, float(param))):
                r["mode"] = t["mode"]
                systems.setdefault(f"{base}|{rec['calib']}", []).append(r)


def choose(systems: dict, pool: list[str], fold: str) -> str:
    """Selection on one dev fold (selection.select checks the fold)."""
    dev = {n: p3.keep(systems[n], fold=fold) for n in pool}
    best, _ = p3.select(dev, {n: rank(n) for n in pool}, fold)
    return best


def reference_pool() -> list[str]:
    return [p3.TEMPLATE] + [n for s in COUNTING for n in names(s)]


def gate(systems: dict) -> dict:
    """Gate S of Phase 3, per dev fold, against the calibrated reference."""
    reference = {f: choose(systems, reference_pool(), f) for f in FOLDS}
    ref = {f: pooled_scores(p3.keep(systems[reference[f]], fold=f, mode="db")) for f in FOLDS}
    passing = {f: [] for f in FOLDS}
    rows = []
    for pipe in p3.PIPES:
        for f in FOLDS:
            per = [choose(systems, names(s, (pipe,)), f) for s in COUNTING]
            best = choose(systems, per, f)
            got = pooled_scores(p3.keep(systems[best], fold=f, mode="db"))
            ok = (got["damage_rate"] <= max(DEV_DAMAGE_LIMIT, ref[f]["damage_rate"])
                  and got["repair_exact"] >= ref[f]["repair_exact"] - 0.05)
            if ok:
                passing[f].append(pipe)
            rows.append([pipe, f, best, p3.f3(got["repair_exact"]), p3.f3(got["damage_rate"]),
                         "yes" if ok else "no"])
    return {"reference": reference, "ref": ref, "passing": passing, "rows": rows}


# ------------------------------------------------------------------ Stage 0


def same_as_phase3(new: list[dict], old: list[dict]) -> list[str]:
    """Differences between M0 records and Phase 3's (paths, first candidates, damage model)."""
    bad = []
    for a, b in zip(new, old):
        key = dataset_key(a)
        rows_a = [(r["input"], r["first"], [list(s) for s in r["path"]]) for r in a["rows"]]
        rows_b = [(r["input"], r["first"], [list(s) for s in r["path"]]) for r in b["rows"]]
        if [x[:2] for x in rows_a] != [x[:2] for x in rows_b]:
            bad.append(f"{key}: rows")
        elif any(len(x[2]) != len(y[2]) or any(p != q or abs(u - v) > 1e-9
                 for (p, u), (q, v) in zip(x[2], y[2])) for x, y in zip(rows_a, rows_b)):
            bad.append(f"{key}: paths")
        elif any(abs(c[k] - d[k]) > 1e-12 for c, d in zip(a["channels"], b["channels"])
                 for k in ("r_sub", "r_del", "r_ins")) or any(
                     c[k] != d[k] for c, d in zip(a["channels"], b["channels"])
                     for k in ("q_sub", "q_ins")):
            bad.append(f"{key}: damage model")
    return bad


def diagnostics(records: list[dict], fold: str) -> list[str]:
    """Surprisal, top-3 hit rate, first-step ranking and learned rates on one dev fold."""
    clean_s, bad_s, hit, by_both, by_g, n = [], [], 0, 0, 0, 0
    rates = defaultdict(list)
    taus, eps = [], []
    for rec in records:
        if rec["fold"] != fold:
            continue
        ds = p3._dataset(*(rec[k] for k in ("mode", "fmt", "level", "rate", "seed", "fold")))
        taus += rec["taus"]
        eps += rec["eps"]
        for ch in rec["channels"]:
            for k in ("r_sub", "r_ins", "r_del"):
                rates[k].append(ch[k])
        for r, clean in zip(rec["rows"], ds.clean):
            row = r["input"]
            damaged = set(edit_positions(row, clean)) if row != clean else set()
            for i, v in enumerate(r["surprisal"]):
                (bad_s if i in damaged else clean_s).append(v)
            if row != clean:
                n += 1
                top = np.argsort(-np.array(r["surprisal"]), kind="stable")[:phase3.N_POS]
                hit += bool(damaged & set(top.tolist()))
                by_both += r["first"] == clean
                by_g += r["first_g"] == clean
    return [f"{np.median(taus):.3f}", f"{min(taus):.3f}-{max(taus):.3f}", f"{np.median(eps):g}",
            f"{np.mean(clean_s):.2f}", f"{np.mean(bad_s):.2f}", p3.f3(hit / n),
            p3.f3(by_both / n), p3.f3(by_g / n),
            *(f"{np.mean(rates[k]):.5f}" for k in ("r_sub", "r_ins", "r_del"))]


def code_check(folder: Path, phase3_folder: Path) -> list[str]:
    """M0 records of the subset against Phase 3's, for every scorer."""
    want = {dataset_key(d) for d in specs(**SUBSET)}
    return [x for s in SCORERS for x in same_as_phase3(load(folder, f"{s}_M0", want),
                                                       load(phase3_folder, s, want))]


def stage0(folder: Path, phase3_folder: Path) -> str:
    want = {dataset_key(d) for d in specs(**SUBSET)}
    old = {s: load(phase3_folder, s, want) for s in SCORERS}
    broken = code_check(folder, phase3_folder)
    print("# Calibration test, Stage 0 (dev subset; exploratory)\n")
    if broken:
        print(f"**Code check failed:** {len(broken)} M0 records differ from Phase 3: {broken[:5]}")
        return "code check failed"
    print("Code check: M0 reproduces Phase 3 on every record of the subset.\n")

    runs = {f"{s}_{v}": load(folder, f"{s}_{v}", want)
            for s in SCORERS for v in ("M0", "M1", "M2", "T0.5", "T0.25")}
    runs |= {f"{TM}_{v}_from-logreg": load(folder, f"{TM}_{v}_from-logreg", want)
             for v in ("M0", *CALIBRATED)}
    systems = {}
    for name, recs in runs.items():
        got = {}
        add_calibrated(got, recs)
        for n, r in got.items():
            _, pipe, param, _cal = n.split("|")
            if pipe == "A+T":
                systems[(name, float(param))] = r
    ref = p3.build_systems(old["wb_counter"])[PHASE3_REFERENCE]

    verdict = {}
    for f in FOLDS:
        print(f"## Fold {f}\n")
        p3.table(["run", "tau median", "tau range", "eps median", "surprisal clean",
                  "surprisal damaged", "top-3 hit", "original best (g+w)", "original best (g)",
                  "r_sub", "r_ins", "r_del"],
                 [[name, *diagnostics(recs, f)] for name, recs in runs.items()])
        print("A+T `repair_exact` / damage by threshold t:\n")
        p3.table(["run", *(f"t={t:g}" for t in phase3.T_GRID)],
                 [[name, *(_cell(systems[(name, t)], f) for t in phase3.T_GRID)]
                  for name in runs])
        r0 = pooled_scores(p3.keep(ref, fold=f))
        passed = []
        for cal in CALIBRATED:  # only the TM with its own damage model counts
            for t in phase3.T_GRID:
                s = pooled_scores(p3.keep(systems[(f"{TM}_{cal}", t)], fold=f))
                if (s["damage_rate"] <= DEV_DAMAGE_LIMIT
                        and s["repair_exact"] >= r0["repair_exact"] - 0.10):
                    passed.append(f"{cal} t={t:g}")
        verdict[f] = bool(passed)
        print(f"S0 on fold {f}: reference `{PHASE3_REFERENCE}` repair_exact "
              f"{r0['repair_exact']:.3f}; needed {r0['repair_exact'] - 0.10:.3f} with damage <= "
              f"{DEV_DAMAGE_LIMIT}. Passing TM systems: {', '.join(passed) or 'none'}.\n")
    out = "pass" if all(verdict.values()) else "Fail (Stage 0)"
    print(f"**Stage 0: {out}**")
    return out


def _cell(recs: list[dict], fold: str) -> str:
    s = pooled_scores(p3.keep(recs, fold=fold))
    return f"{s['repair_exact']:.3f} / {s['damage_rate']:.3f}"


# ------------------------------------------------------------------ Stage 1 and 2


def all_systems(folder: Path, phase3_folder: Path) -> tuple[dict, list[dict]]:
    """Phase 3's systems (M0) plus the calibrated ones, and the calibrated records."""
    want = {dataset_key(d) for d in specs()}
    old = [r for s in SCORERS for r in p3.load_records(phase3_folder, (s,), (0.1, 0.3, 0.5))]
    systems = p3.build_systems(old)
    calibrated = []
    for s in SCORERS:
        for v in CALIBRATED:
            recs = load(folder, f"{s}_{v}", want)
            add_calibrated(systems, recs)
            calibrated += recs
    return systems, calibrated


def select_all(systems: dict) -> tuple[dict, dict]:
    g = gate(systems)
    choice = {f: choose(systems, names(TM, g["passing"][f]), f) for f in FOLDS
              if g["passing"][f]}
    return g, choice


def stop_rule_s1(systems: dict, g: dict, choice: dict) -> dict[str, dict]:
    """Per dev fold: the chosen TM system against the reference, DB, single level, in fold."""
    out = {}
    for f in FOLDS:
        where = {"fold": f, "mode": "db", "level": "single"}
        r = pooled_scores(p3.keep(systems[g["reference"][f]], **where))
        if f not in choice:
            out[f] = {"tm": None, "pass": False}
            continue
        m = pooled_scores(p3.keep(systems[choice[f]], **where))
        out[f] = {"tm": m, "ref": r,
                  "pass": m["repair_exact"] >= r["repair_exact"] - 0.05
                  and m["damage_rate"] <= max(DEV_DAMAGE_LIMIT, r["damage_rate"])}
    return out


def dev_report(systems: dict, records: list[dict]) -> str:
    g, choice = select_all(systems)
    print("# Calibration test, Stage 1 (dev folds only; exploratory)\n")
    for f in FOLDS:
        r = g["ref"][f]
        print(f"Fold {f}: reference `{g['reference'][f]}` (dev repair_exact "
              f"{r['repair_exact']:.3f}, damage {r['damage_rate']:.3f}); TM system "
              f"`{choice.get(f, 'none: no pipeline passes gate S')}`.\n")
    print("## Gate S\n")
    p3.table(["pipeline", "dev fold", "best counting", "dev repair_exact", "dev damage",
              "passes"], g["rows"])
    s1 = stop_rule_s1(systems, g, choice)
    print("## Stop rule S1 (DB, single level, in fold)\n")
    p3.table(["fold", "TM repair_exact", "TM damage", "reference repair_exact",
              "reference damage", "passes"],
             [[f, *((p3.f3(v["tm"]["repair_exact"]), p3.f3(v["tm"]["damage_rate"]),
                     p3.f3(v["ref"]["repair_exact"]), p3.f3(v["ref"]["damage_rate"]))
                    if v["tm"] else ("-",) * 4), "yes" if v["pass"] else "no"]
              for f, v in s1.items()])
    out = "pass" if all(v["pass"] for v in s1.values()) else "Fail (dev)"
    print(f"**Stage 1: {out}**\n")

    for f in FOLDS:
        print(f"## All systems on dev fold {f}, DB: repair_exact / damage\n")
        rows = []
        for n in sorted(systems, key=rank):
            cells = []
            for lv in LEVELS:
                s = pooled_scores(p3.keep(systems[n], fold=f, mode="db", level=lv))
                cells.append(f"{s['repair_exact']:.3f} / {s['damage_rate']:.3f}")
            rows.append([n.replace("|", " "), *cells])
        p3.table(["system", *LEVELS], rows)

    print("## Fitted temperature and learned rates, per scorer, method and format\n")
    agg = defaultdict(lambda: defaultdict(list))
    for rec in records:
        a = agg[(rec["scorer"], rec["calib"], rec["fmt"])]
        a["tau"] += rec["taus"]
        a["eps"] += rec["eps"]
        for ch in rec["channels"]:
            for k in ("r_sub", "r_ins", "r_del"):
                a[k].append(ch[k])
    p3.table(["scorer", "method", "format", "tau median", "eps median", "r_sub", "r_ins",
              "r_del"],
             [[*key, f"{np.median(a['tau']):.3f}", f"{np.median(a['eps']):g}",
               *(f"{np.mean(a[k]):.5f}" for k in ("r_sub", "r_ins", "r_del"))]
              for key, a in sorted(agg.items())])
    return out


def stage2(systems: dict, n_boot: int = 10_000) -> str:
    g, choice = select_all(systems)
    if not all(v["pass"] for v in stop_rule_s1(systems, g, choice).values()):
        raise SystemExit("stop rule S1 failed: no cross-fitted number is computed")
    ref = g["reference"]
    method, reference = p3.crossed(systems, choice), p3.crossed(systems, ref)
    primary = p3.compare(p3.keep(method, mode="db"), p3.keep(reference, mode="db"), n_boot)
    outcome = p3.label(primary)
    print("# Calibration test, Stage 2 (cross-fitted; exploratory)\n")
    print(f"TM chosen on A: `{choice['A']}`, on B: `{choice['B']}`. Reference: `{ref['A']}`, "
          f"`{ref['B']}`.\n")
    p3.level_table(primary)
    repairs = (pooled_scores(p3.keep(method, mode="db"))["repair_exact"] >= 0.05
               and all(v["damage"]["passes"] for v in primary.values()))
    print(f"**Outcome (exploratory): {outcome}**")
    print(f"H1: the TM {'repairs' if repairs else 'does not repair'}.\n")
    for mode in MODES[1:]:
        print(f"## {mode} mode, same systems\n")
        p3.level_table(p3.compare(p3.keep(method, mode=mode), p3.keep(reference, mode=mode),
                                  n_boot))
    print("## Same pipeline and calibration, only the scorer differs (DB)\n")
    for s in ("logreg", "wb_counter"):
        same = {}
        for f in FOLDS:
            _, pipe, _, *cal = choice[f].split("|")
            same[f] = choose(systems, names(s, (pipe,), (cal[0] if cal else "M0",)), f)
        print(f"### {s} ({same['A']}, {same['B']})\n".replace("|", " "))
        p3.level_table(p3.compare(p3.keep(method, mode="db"),
                                  p3.keep(p3.crossed(systems, same), mode="db"), n_boot))
    return outcome


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    stage = ap.add_mutually_exclusive_group(required=True)
    stage.add_argument("--code-check", action="store_true")
    stage.add_argument("--stage0", action="store_true")
    stage.add_argument("--dev-only", action="store_true")
    stage.add_argument("--stage2", action="store_true")
    ap.add_argument("--folder", type=Path, default=Path("results/calib"))
    ap.add_argument("--phase3", type=Path, default=Path("results/phase3"))
    args = ap.parse_args(argv)
    if args.code_check:
        broken = code_check(args.folder, args.phase3)
        print(f"{len(broken)} M0 records differ from Phase 3 {broken[:5]}")
        raise SystemExit(1 if broken else 0)
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        if args.stage0:
            name = "stage0.md"
            stage0(args.folder, args.phase3)
        else:
            systems, records = all_systems(args.folder, args.phase3)
            if args.dev_only:
                name = "dev.md"
                dev_report(systems, records)
            else:
                name = "stage2.md"
                stage2(systems)
    (args.folder / name).write_text(text.getvalue(), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text.getvalue())


if __name__ == "__main__":
    main()
