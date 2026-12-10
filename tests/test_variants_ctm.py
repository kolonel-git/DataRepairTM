import numpy as np
import pytest

pytest.importorskip("tmu")

from datarepair.variants.tm_convolutional import Convolutional

ROWS = [f"20{a}{b}-1{b}-{a}{b}" for a in "0123456789" for b in "0123"]


def test_image_never_shows_the_target_character():
    alphabet = sorted(set("".join(ROWS)))
    sc = Convolutional(alphabet, clauses=20, window=3, maxlit=4, seed=1, epochs=1).fit(ROWS[:10])
    row = "2051-12-30"
    imgs = sc._images([row])
    for i in range(len(row)):
        other = row[:i] + ("-" if row[i] != "-" else "7") + row[i + 1:]
        assert np.array_equal(imgs[i], sc._images([other])[i])


def test_raw_shapes_match_rows():
    alphabet = sorted(set("".join(ROWS)))
    sc = Convolutional(alphabet, clauses=20, window=3, maxlit=4, seed=1, epochs=1).fit(ROWS[:10])
    out = sc.raw(ROWS[10:13])
    assert [len(v) for v in out] == [10, 10, 10]
    assert out[0].shape[1] == len(alphabet)
