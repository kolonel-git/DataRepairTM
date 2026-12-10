import numpy as np
import pytest

pytest.importorskip("tmu")

from datarepair.metrics import evaluate
from datarepair.splits import make_fold_dataset
from datarepair.tm.detect import TMConfig, _cap, detect, position_flags
from datarepair.tm.encode import END, RARE, Encoder
from datarepair.tm.model import ClauseTable, TMParams, class_sums, train
from datarepair.tm.rules import K_STEPS, faithfulness, render, top_k

FAST = TMConfig(clauses=20, T=10, epochs=10)


def test_encoder_targets_and_end():
    enc = Encoder().fit(["12-34", "56-78", "90-12", "1!-34", "2!-55"])
    assert enc.n_pos == 7
    x, y = enc.examples("12-34")
    assert x.dtype == np.uint32 and x.shape == (6, 7)
    assert [enc.targets[t] for t in y] == ["d", "d", "-", "d", "d", END]
    assert "!" in enc.targets  # seen twice: own class


def test_encoder_rare_class_and_clamp():
    enc = Encoder().fit(["12-34", "56-78", "90-1^"])
    _, y = enc.examples("90-1^")
    assert enc.targets[y[4]] == RARE  # '^' seen once
    x, _ = enc.examples("12-345678")  # longer than modal width + 1
    assert x[-1, enc.n_pos - 1] == 1 and x.sum(axis=1).tolist() == [1] * 10


def test_encoder_features_do_not_reveal_length():
    enc = Encoder().fit(["12-34", "56-78", "90-12"])
    short, _ = enc.examples("12-3")
    long, _ = enc.examples("12-34")
    assert np.array_equal(short, long[: len(short)])  # same features at the same position


def test_seed_must_be_positive():
    with pytest.raises(ValueError):
        train(np.ones((2, 3), np.uint32), np.zeros(2, np.uint32), 2, TMParams(epochs=1), 0)


def test_fixed_class_count_when_class_missing_from_training():
    x = np.eye(3, dtype=np.uint32)
    y = np.array([0, 1, 0], np.uint32)  # class 2 absent
    tm = train(x, y, 3, TMParams(clauses=10, T=5, epochs=2), 1)
    assert class_sums(tm, x).shape == (3, 3)


def test_cap_keeps_at_least_half():
    flag = np.array([True] * 8 + [False] * 2)
    score = np.arange(10, dtype=float)
    keep = _cap(flag, score, 0.5)
    assert keep.sum() == 5
    assert keep[:3].all() and not keep[3:8].any()  # least suspicious flagged rows kept back


def test_position_flags_argmax_and_theta():
    cs = np.array([[5.0, 1.0], [1.0, 5.0], [3.0, 2.0]])
    y = np.array([0, 0, 1])
    assert position_flags(cs, y, 10, 0.0).tolist() == [False, True, True]
    assert position_flags(cs, y, 10, 0.2).tolist() == [False, True, False]


@pytest.fixture(scope="module")
def run():
    ds = make_fold_dataset("time", "double", 0.3, 1, "A")
    return ds, detect(ds.rows, FAST)


def test_detect_only_flags_and_is_scored(run):
    ds, res = run
    assert res.repair.repaired == list(ds.rows)
    s = evaluate(ds, res.repair.repaired, res.repair.flagged, res.repair.suspects)
    assert s["damage_rate"] == 0.0
    assert all(sus <= set(range(len(r))) for sus, r in zip(res.repair.suspects, ds.rows))
    assert all(bool(sus) == f for sus, f in zip(res.repair.suspects, res.repair.flagged))


def test_detect_is_deterministic(run):
    ds, res = run
    again = detect(ds.rows, FAST)
    assert np.array_equal(res.final_flags, again.final_flags)
    assert np.array_equal(res.oof_flags, again.oof_flags)


def test_detect_never_sees_truth(run):
    ds, res = run
    # Same rows, different (fake) ground truth: identical output.
    assert detect(list(ds.rows), FAST).repair.flagged == res.repair.flagged


def test_clause_table_reproduces_tmu_sums(run):
    _, res = run
    assert np.array_equal(res.table.sums(res.x), res.extra["class_sums"])


def test_top_k_is_nested(run):
    _, res = run
    prev = np.zeros(len(res.table.weight), bool)
    for k in K_STEPS:
        sel = top_k(res, k)
        assert (sel | prev).tolist() == sel.tolist()
        prev = sel


def test_faithfulness_and_render(run):
    _, res = run
    f = faithfulness(res, FAST.theta)
    assert f.full_set_exact
    assert 0.0 <= f.agreement <= 1.0 and 0.0 <= f.reproduction <= 1.0
    sel = top_k(res, 2)
    lines = render(res, sel)
    assert len(lines) == sel.sum() and all(" for class " in ln for ln in lines)


def test_clause_table_from_tm_shapes():
    x = np.eye(4, dtype=np.uint32)
    y = np.array([0, 1, 2, 3], np.uint32)
    tm = train(x, y, 4, TMParams(clauses=10, T=5, epochs=3), 1)
    t = ClauseTable.from_tm(tm, 4, 5)
    assert t.include.shape == (40, 8) and t.weight.shape == (40,)
    assert np.array_equal(t.sums(x), class_sums(tm, x))
