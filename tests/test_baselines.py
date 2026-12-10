import pytest

from datarepair.baselines import (
    learn_template,
    nearest_neighbour,
    ngram_lm,
    position_consensus,
    shape_template,
)
from datarepair.data import make_dataset
from datarepair.formats import FIXED_WIDTH
from datarepair.metrics import evaluate

TEMPLATE_METHODS = [position_consensus, shape_template, nearest_neighbour]
CLEAN_DATES = [f"20{y:02d}-0{m}-1{d}" for y in range(10, 30) for m in (1, 2, 3) for d in (0, 1)]


def test_template_learns_date_format():
    t = learn_template(CLEAN_DATES)
    assert len(t.slots) == 10
    assert t.slots[4].accepted == {"-"} and t.slots[4].fill == "-"
    assert t.slots[0].accepted == {"d"}
    assert t.conforms("2015-02-11") and not t.conforms("2015-02-1!")


def test_isbn_check_digit_x_is_accepted():
    rows = [f"{i % 10}-1234-5678-{'X' if i % 10 == 0 else i % 9 + 1}" for i in range(100)]
    t = learn_template(rows)
    assert t.conforms("1-1234-5678-X")


def test_consensus_and_shape_repair_symbol_on_delimiter():
    rows = CLEAN_DATES + ["2015!02-11"]
    for m in (position_consensus, shape_template):
        assert m(rows).repaired[-1] == "2015-02-11"


def test_shape_template_handles_insertion_and_deletion():
    rows = CLEAN_DATES + ["2015-02-11!", "015-02-11", "2015--02-11"]
    out = shape_template(rows).repaired
    assert out[-3] == "2015-02-11"  # appended symbol
    assert out[-1] == "2015-02-11"  # inserted delimiter
    assert out[-2][3:] == "5-02-11" and len(out[-2]) == 10  # missing leading digit refilled
    # position-wise consensus cannot realign after a deletion: every later position is shifted
    assert position_consensus(rows).repaired[-2] != "2015-02-11"


@pytest.mark.parametrize("method", TEMPLATE_METHODS)
def test_conforming_rows_untouched(method):
    out = method(CLEAN_DATES)
    assert list(out.repaired) == CLEAN_DATES and not any(out.flagged)


@pytest.mark.parametrize("method", TEMPLATE_METHODS + [ngram_lm])
def test_output_shape(method):
    ds = make_dataset("date", "triple", 0.3, seed=1)
    out = method(ds.rows)
    assert len(out.repaired) == len(ds.rows)
    assert len(out.flagged) == len(ds.rows)


@pytest.mark.parametrize("fmt", FIXED_WIDTH)
@pytest.mark.parametrize("method", TEMPLATE_METHODS)
def test_template_methods_do_not_damage_clean_rows_single(method, fmt):
    ds = make_dataset(fmt, "single", 0.3, seed=1)
    m = evaluate(ds, *_unpack(method(ds.rows)))
    assert m["damage_rate"] == 0.0
    assert m["detect_recall"] == 1.0


def test_consensus_and_shape_reduce_edit_distance_on_single():
    # nearest_neighbour is excluded on purpose: replacing a whole row with another row
    # increases edit distance on average, which is what the baseline is meant to show.
    ds = make_dataset("date", "single", 0.3, seed=1)
    for method in (position_consensus, shape_template):
        m = evaluate(ds, *_unpack(method(ds.rows)))
        assert m["edit_dist_reduction"] > 0


def test_ngram_lm_flags_unseen_symbol_and_truncates_append():
    rows = CLEAN_DATES * 3 + ["2015-02-11!"]
    out = ngram_lm(rows)
    assert out.repaired[-1] == "2015-02-11" and out.flagged[-1]
    assert not any(out.flagged[:-1])


def _unpack(r):
    return r.repaired, r.flagged, r.suspects


# ---- baseline 6 (needs scikit-learn) ----

pytest.importorskip("sklearn")
from datarepair.baselines import masked_lr, masked_rf

MASKED = [masked_lr, masked_rf]


@pytest.mark.parametrize("method", MASKED)
def test_masked_output_shape_and_determinism(method):
    ds = make_dataset("date", "triple", 0.3, seed=1)
    a, b = method(ds.rows), method(ds.rows)
    assert len(a.repaired) == len(ds.rows) == len(a.flagged) == len(a.suspects)
    assert list(a.repaired) == list(b.repaired)


@pytest.mark.parametrize("method", MASKED)
def test_masked_repairs_delimiter_corruption(method):
    rows = CLEAN_DATES * 2 + ["2015!02-11"]
    out = method(rows)
    assert out.flagged[-1] and out.repaired[-1] == "2015-02-11"


@pytest.mark.parametrize("method", MASKED)
def test_masked_predictions_are_out_of_fold(method):
    # A row's own corrupted character must not be memorised: a unique symbol is flagged.
    ds = make_dataset("date", "single", 0.1, seed=1)
    m = evaluate(ds, *_unpack(method(ds.rows)))
    assert m["detect_recall"] > 0.5


def test_ngram_is_leave_one_out():
    # Context "ab" is seen 21 times with x/y/z. In-sample, the row's own "ab!" count lifts
    # P("!" | "ab") to about 0.05, above the 0.02 threshold, so the symbol is missed.
    # Leave-one-out removes that count and the symbol is flagged.
    from datarepair.baselines import _ngram

    rows = ["ab" + c for c in "xyz"] * 7 + ["ab!"]
    assert not _ngram(rows, leave_one_out=False).flagged[-1]
    loo = ngram_lm(rows)
    assert loo.flagged[-1] and loo.repaired[-1] != "ab!"
    assert not any(loo.flagged[:-1])
