from datarepair.data import LEVELS
from datarepair.splits import make_fold_dataset
from datarepair.variants.datasets import make_dataset
from datarepair.variants.hardmode import hard_pairs


def test_db_mode_matches_fold_dataset():
    for fmt in ("date", "url"):
        a = make_dataset("db", fmt, "double", 0.3, 2, "B")
        b = make_fold_dataset(fmt, "double", 0.3, 2, "B")
        assert a == b


def test_hard_mode_stays_in_alphabet_and_differs():
    for fmt in ("date", "time", "isbn", "url"):
        for level in LEVELS:
            ps = hard_pairs(fmt, level)
            alphabet = set("".join(o for o, _ in ps))
            assert all(m != o for o, m in ps)
            assert all(set(m) <= alphabet for _, m in ps)


def test_hard_mode_is_deterministic_and_shares_originals():
    a = make_dataset("hard", "time", "single", 0.3, 1, "A")
    b = make_dataset("hard", "time", "single", 0.3, 1, "A")
    db = make_dataset("db", "time", "single", 0.3, 1, "A")
    assert a == b
    assert a.clean == db.clean and a.ids == db.ids
    assert [r != c for r, c in zip(a.rows, a.clean)] == list(db.corrupted)
