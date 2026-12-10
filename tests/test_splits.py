import random
from collections import Counter

import pytest

from datarepair import baselines
from datarepair.data import LEVELS, load_mutations, make_dataset
from datarepair.formats import FIXED_WIDTH, MUTATED_FORMATS
from datarepair.metrics import evaluate, pooled_scores, row_outcomes
from datarepair.runner import do_nothing, run_fold_grid
from datarepair.selection import LeakageError, check_fold, select
from datarepair.splits import (
    FOLDS,
    compute_split,
    load_split,
    make_fold_dataset,
    originals,
)
from datarepair.stats import clopper_pearson_upper, damage_bound, noninferiority


@pytest.mark.parametrize("fmt", MUTATED_FORMATS)
def test_originals_identical_across_levels(fmt):
    base = Counter(o for o, _ in load_mutations(fmt, LEVELS[0]))
    for level in LEVELS[1:]:
        assert Counter(o for o, _ in load_mutations(fmt, level)) == base


def test_committed_split_matches_computation_and_balance():
    split = load_split()  # raises if the committed file drifted
    expected = {"url": (54, 46)}
    for fmt in MUTATED_FORMATS:
        c = Counter(split[fmt][o] for o in originals(fmt))
        assert (c["A"], c["B"]) == expected.get(fmt, (50, 50))


def test_duplicates_stay_together():
    split = compute_split(["x", "y", "x", "z", "x"])
    assert set(split) == {"x", "y", "z"}  # one entry per distinct original


def test_split_independent_of_seeded_sampling():
    # The fold must not equal the corrupted set any seed would pick at p = 0.5.
    for fmt in FIXED_WIDTH:
        orig = originals(fmt)
        fold_a = {i for i, o in enumerate(orig) if load_split()[fmt][o] == "A"}
        for seed in range(1, 6):
            picked = set(random.Random(seed).sample(range(len(orig)), len(fold_a)))
            assert picked != fold_a


@pytest.mark.parametrize("fmt", FIXED_WIDTH)
def test_fold_datasets_disjoint_and_complete(fmt):
    a = make_fold_dataset(fmt, "double", 0.3, 1, "A")
    b = make_fold_dataset(fmt, "double", 0.3, 1, "B")
    assert not set(a.clean) & set(b.clean)
    assert sorted(a.ids + b.ids) == list(range(100))
    assert sum(a.corrupted) == sum(b.corrupted) == 15
    assert a == make_fold_dataset(fmt, "double", 0.3, 1, "A")  # deterministic


def test_fold_dataset_rejects_bad_args():
    with pytest.raises(ValueError):
        make_fold_dataset("date", "single", 0.1, 1, "C")
    with pytest.raises(ValueError):
        make_fold_dataset("date", "single", 0.1, 0, "A")


@pytest.mark.parametrize("method", [do_nothing, baselines.shape_template])
def test_row_outcomes_reproduce_evaluate(method):
    ds = make_dataset("time", "triple", 0.3, 2)
    res = method(ds.rows)
    full = evaluate(ds, res.repaired, res.flagged, res.suspects)
    pooled = pooled_scores(row_outcomes(ds, res.repaired, res.flagged, res.suspects))
    for k in ("n_rows", "n_corrupted", "detect_f1", "locate_f1", "repair_exact", "damage_rate"):
        assert pooled[k] == pytest.approx(full[k], nan_ok=True), k


def test_run_fold_grid_rows_match_runs():
    runs, rows = run_fold_grid({"do_nothing": do_nothing}, ["date"], ["single"], [0.1], [1])
    assert [r["fold"] for r in runs] == list(FOLDS)
    assert len(rows) == 100
    assert all(r["method"] == "do_nothing" and not r["flagged"] for r in rows)


def _records(fold):
    _, rows = run_fold_grid({"do_nothing": do_nothing}, ["date"], ["single"], [0.3], [1], [fold])
    return rows


def test_selection_guard_refuses_test_fold():
    check_fold(_records("A"), "A")
    with pytest.raises(LeakageError):
        check_fold(_records("B"), "A")
    tampered = [dict(r, fold="A") for r in _records("B")]
    with pytest.raises(LeakageError):
        check_fold(tampered, "A")


def test_selection_rule_prefers_feasible_then_smaller():
    recs = _records("A")
    perfect = [dict(r, correct=True, output=r["original"]) for r in recs]
    damaging = [dict(r, correct=False) for r in recs]
    best, _ = select({"big": perfect, "small": perfect, "bad": damaging},
                     {"big": 10, "small": 1, "bad": 0}, "A")
    assert best == "small"


@pytest.mark.parametrize("x,n,bound", [(0, 50, 0.058), (0, 100, 0.030), (1, 150, 0.031),
                                       (6, 300, 0.039), (7, 300, 0.043)])
def test_clopper_pearson_matches_design_doc(x, n, bound):
    assert clopper_pearson_upper(x, n) == pytest.approx(bound, abs=0.0005)


def test_noninferiority_identical_methods():
    recs = _records("A")
    out = noninferiority(recs, recs, n_boot=200)
    assert out["diff"] == 0 and out["noninferior"]


def test_noninferiority_detects_worse_method():
    recs = _records("A")
    perfect = [dict(r, correct=True) for r in recs]
    out = noninferiority(recs, perfect, n_boot=200)  # do_nothing vs a perfect repairer
    assert out["diff"] == -1 and not out["noninferior"]


def test_damage_bound_zero_damage_at_35_originals_fails_upper():
    out = damage_bound(_records("A"), n_boot=200)  # 35 clean originals, none damaged
    assert out["damage"] == 0 and out["damaged_originals"] == 0
    assert out["upper_clopper_pearson"] > 0.04 and not out["passes"]


def test_phase2_selection_uses_f1_and_false_alarms():
    recs = _records("A")
    exact = [dict(r, flagged=r["corrupted"]) for r in recs]  # perfect detector
    noisy = [dict(r, flagged=True) for r in recs]  # flags everything: recall 1, false alarms
    quiet = [dict(r, flagged=False) for r in recs]
    sizes = {"exact": 100, "noisy": 1, "quiet": 1}
    best, scores = select({"exact": exact, "noisy": noisy, "quiet": quiet}, sizes, "A",
                          objective="detect_f1", constraint="false_alarm_rate")
    assert best == "exact"
    assert scores["noisy"]["false_alarm_rate"] == 1.0 and scores["exact"]["false_alarm_rate"] == 0
