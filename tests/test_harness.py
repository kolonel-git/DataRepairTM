import math

import pytest

from datarepair.data import LEVELS, load_clean, load_mutations, make_dataset
from datarepair.formats import MUTATED_FORMATS, is_valid
from datarepair.metrics import edit_distance, edit_positions, evaluate


def test_edit_distance():
    assert edit_distance("kitten", "sitting") == 3
    assert edit_distance("", "abc") == 3
    assert edit_distance("abc", "abc") == 0


def test_edit_positions():
    assert edit_positions("20!0-01-01", "2000-01-01") == {2}
    assert edit_positions("2000-01-01", "2000-01-01") == set()
    assert edit_positions("2000-01-01!", "2000-01-01") == {10}
    assert edit_positions("224-01-01", "2024-01-01") == {1}  # deletion
    assert edit_positions("2000-01-0", "2000-01-01") == {8}  # truncation clamps to last index


@pytest.mark.parametrize("fmt", [f for f in MUTATED_FORMATS if f != "url"])
def test_combined_clean_rows_valid(fmt):
    rows = load_clean(fmt)
    assert len(rows) == 100
    assert all(is_valid(fmt, r) for r in rows)


def test_combined_url_file_has_invalid_rows():
    # data/combined/url.txt keeps spaces ("hello world") that the DB originals encode as %20,
    # so it is not a trustworthy clean set. Ground truth must come from the DB originals.
    assert sum(not is_valid("url", r) for r in load_clean("url")) == 9


@pytest.mark.parametrize("fmt", MUTATED_FORMATS)
@pytest.mark.parametrize("level", LEVELS)
def test_mutation_db_loads(fmt, level):
    pairs = load_mutations(fmt, level)
    assert len(pairs) == 100
    assert all(o != m for o, m in pairs)
    assert all(is_valid(fmt, o) for o, _ in pairs)
    assert not any(is_valid(fmt, m) for _, m in pairs)


def test_make_dataset_rate_and_determinism():
    a = make_dataset("date", "single", 0.3, seed=1)
    b = make_dataset("date", "single", 0.3, seed=1)
    c = make_dataset("date", "single", 0.3, seed=2)
    assert a == b and a != c
    assert sum(a.corrupted) == 30
    assert make_dataset("date", "single", 0.0, seed=1).rows == a.clean


def test_make_dataset_rejects_bad_args():
    with pytest.raises(ValueError):
        make_dataset("date", "single", 1.5, seed=1)
    with pytest.raises(ValueError):
        make_dataset("date", "single", 0.3, seed=0)


@pytest.mark.parametrize("fmt", MUTATED_FORMATS)
@pytest.mark.parametrize("level", LEVELS)
def test_oracle_scores_perfect(fmt, level):
    ds = make_dataset(fmt, level, 0.3, seed=1)
    m = evaluate(ds, list(ds.clean))
    assert m["detect_f1"] == 1.0
    assert m["locate_f1"] == 1.0
    assert m["repair_exact"] == 1.0
    assert m["damage_rate"] == 0.0


@pytest.mark.parametrize("fmt", MUTATED_FORMATS)
def test_do_nothing_scores_floor(fmt):
    ds = make_dataset(fmt, "single", 0.3, seed=1)
    m = evaluate(ds, list(ds.rows))
    assert m["detect_recall"] == 0.0 and m["detect_f1"] == 0.0
    assert m["repair_exact"] == 0.0
    assert m["damage_rate"] == 0.0
    assert m["edit_dist_reduction"] == 0.0


def test_damage_rate_counts_changed_clean_rows():
    ds = make_dataset("date", "single", 0.3, seed=1)
    rep = [r if t else r + "x" for r, t in zip(ds.rows, ds.corrupted)]
    assert evaluate(ds, rep)["damage_rate"] == 1.0


def test_zero_rate_has_no_corrupted_rows():
    ds = make_dataset("date", "single", 0.0, seed=1)
    m = evaluate(ds, list(ds.rows))
    assert m["n_corrupted"] == 0 and math.isnan(m["repair_exact"])
