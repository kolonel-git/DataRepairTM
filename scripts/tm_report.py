"""Phase 2 analysis of the TM grid (D-043, D-044). Written before any grid result was read.

1. Rebuild per-row records for every task from the deterministic fold datasets.
2. Selection per dev fold with the pre-registered Phase 2 rule (selection.select with
   objective detect_f1, constraint false_alarm_rate). Cross-fit: configuration chosen on A is
   scored on B and vice versa.
3. References on the same fold datasets: shape_template, probe_symbol_or_length,
   probe_position_support.
4. Phase 2 exit per (format, level, rate) cell, pooled micro over both folds and five seeds:
   detection F1 >= 0.95 (sanity gate), with the per-dataset minimum also shown; clean-row
   false-alarm rate (reported, not gated); row agreement with both probes; rule faithfulness
   (share of datasets whose top-k set passes both thresholds, k distribution, rules, literals);
   out-of-fold vs final flag agreement.

    .venv/Scripts/python.exe scripts/tm_report.py --grid results/tm_grid
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

from datarepair import baselines
from datarepair.metrics import pooled_scores, row_outcomes
from datarepair.probes import probe_position_support, probe_symbol_or_length
from datarepair.selection import select
from datarepair.splits import FOLDS, make_fold_dataset

REFERENCES = {
    "shape_template": baselines.shape_template,
    "probe_symbol_or_length": probe_symbol_or_length,
    "probe_position_support": probe_position_support,
}
CELL = ("fmt", "level", "rate")


@cache
def dataset(fold, fmt, level, rate, seed):
    return make_fold_dataset(fmt, level, rate, seed, fold)


def load_tasks(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def records_for(task: dict) -> list[dict]:
    ds = dataset(task["fold"], task["fmt"], task["level"], task["rate"], task["seed"])
    recs = row_outcomes(ds, list(ds.rows), task["flagged"], [set(s) for s in task["suspects"]])
    return [{"method": task["config"], **r} for r in recs]


def reference_records(keys) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for fold, fmt, level, rate, seed in sorted(keys):
        ds = dataset(fold, fmt, level, rate, seed)
        for name, method in REFERENCES.items():
            res = method(ds.rows)
            out[name] += [{"method": name, **r} for r in
                          row_outcomes(ds, res.repaired, res.flagged, res.suspects)]
    return out


def by_cell(records):
    g = defaultdict(list)
    for r in records:
        g[tuple(r[k] for k in CELL)].append(r)
    return g


def per_dataset_f1(records):
    g = defaultdict(list)
    for r in records:
        g[(r["fold"], r["fmt"], r["level"], r["rate"], r["seed"])].append(r)
    return {k: pooled_scores(v)["detect_f1"] for k, v in g.items()}


def agreement(a, b):
    key = ("fold", "fmt", "level", "rate", "seed", "id")
    fb = {tuple(r[k] for k in key): r["flagged"] for r in b}
    return statistics.fmean(r["flagged"] == fb[tuple(r[k] for k in key)] for r in a)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", type=Path, default=Path("results/tm_grid"))
    args = ap.parse_args()
    tasks = load_tasks(args.grid / "tasks.jsonl")
    sizes = {t["config"]: t["size"] for t in tasks}
    expected = len(sizes) * len({(t["fold"], t["fmt"], t["level"], t["rate"], t["seed"])
                                 for t in tasks})
    if len(tasks) != expected:
        raise SystemExit(f"incomplete grid: {len(tasks)} of {expected} tasks")

    recs: dict[tuple[str, str], list[dict]] = defaultdict(list)  # (fold, config) -> records
    for t in tasks:
        recs[(t["fold"], t["config"])] += records_for(t)

    chosen, dev_scores, test_recs, test_tasks = {}, {}, [], []
    for dev, test in (("A", "B"), ("B", "A")):
        assert {dev, test} == set(FOLDS)
        dev_recs = {c: recs[(dev, c)] for c in sizes}
        best, scores = select(dev_recs, sizes, dev, objective="detect_f1",
                              constraint="false_alarm_rate")
        chosen[dev] = best
        dev_scores[dev] = scores[best]
        test_recs += recs[(test, best)]
        test_tasks += [t for t in tasks if t["fold"] == test and t["config"] == best]

    keys = {(t["fold"], t["fmt"], t["level"], t["rate"], t["seed"]) for t in tasks}
    refs = reference_records(keys)

    lines = ["# Phase 2 grid report", ""]
    lines.append(f"Tasks: {len(tasks)}; configurations: {len(sizes)}.")
    for dev, test in (("A", "B"), ("B", "A")):
        best = chosen[dev]
        test_score = pooled_scores(recs[(test, best)])
        lines.append(f"- Chosen on {dev}: `{best}`; dev F1 {dev_scores[dev]['detect_f1']:.3f}, "
                     f"dev false alarms {dev_scores[dev]['false_alarm_rate']:.4f}; "
                     f"test ({test}) F1 {test_score['detect_f1']:.3f}, "
                     f"false alarms {test_score['false_alarm_rate']:.4f}.")
    lines.append(f"- Same configuration on both folds: {chosen['A'] == chosen['B']}.")
    lines += ["", "## Detection (cross-fitted test folds, pooled over folds and seeds)", "",
              ("| fmt | level | rate | TM F1 | TM min | gate | false alarms | shape_template F1 "
              "| symbol_or_length F1 | position_support F1 | agree SoL | agree PS |"),
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    tm_cells = by_cell(test_recs)
    ref_cells = {n: by_cell(v) for n, v in refs.items()}
    tm_min = defaultdict(lambda: 1.0)
    for k, f in per_dataset_f1(test_recs).items():
        tm_min[k[1:4]] = min(tm_min[k[1:4]], f)
    n_pass = 0
    for cell in sorted(tm_cells):
        s = pooled_scores(tm_cells[cell])
        ok = s["detect_f1"] >= 0.95
        n_pass += ok
        rf = {n: pooled_scores(ref_cells[n][cell])["detect_f1"] for n in REFERENCES}
        a_sol = agreement(tm_cells[cell], ref_cells["probe_symbol_or_length"][cell])
        a_ps = agreement(tm_cells[cell], ref_cells["probe_position_support"][cell])
        lines.append(f"| {cell[0]} | {cell[1]} | {cell[2]} | {s['detect_f1']:.3f} | "
                     f"{tm_min[cell]:.3f} | {'pass' if ok else 'FAIL'} | "
                     f"{s['false_alarm_rate']:.4f} | {rf['shape_template']:.3f} | "
                     f"{rf['probe_symbol_or_length']:.3f} | {rf['probe_position_support']:.3f} | "
                     f"{a_sol:.3f} | {a_ps:.3f} |")
    lines.append("")
    lines.append(f"Cells passing the F1 gate: {n_pass} of {len(tm_cells)}.")

    faith_pass = [t["faith_k"] is not None for t in test_tasks]
    lines += ["", "## Rules and self-vouching (cross-fitted test tasks)", "",
              (f"- Top-k rule sets passing both 95% thresholds: {sum(faith_pass)} of "
              f"{len(faith_pass)} datasets."),
              f"- k distribution: {dict(sorted(Counter(t['faith_k'] for t in test_tasks).items(), key=str))}.",
              (f"- Rules per model (mean): {statistics.fmean(t['faith_rules'] for t in test_tasks):.1f}; "
              f"literals per rule (mean): {statistics.fmean(t['faith_literals'] for t in test_tasks):.2f}."),
              (f"- Full clause set reproduces TMU sums exactly: "
              f"{all(t['full_set_exact'] for t in test_tasks)}."),
              (f"- Out-of-fold vs final flag agreement: mean "
              f"{statistics.fmean(statistics.fmean(a == b for a, b in zip(t['oof'], t['flagged'])) for t in test_tasks):.3f}, "
              f"min {min(statistics.fmean(a == b for a, b in zip(t['oof'], t['flagged'])) for t in test_tasks):.3f}."),
              f"- Runtime per task: mean {statistics.fmean(t['seconds'] for t in tasks):.1f} s."]
    out = args.grid / "report.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
