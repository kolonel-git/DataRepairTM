import numpy as np
import pytest

pytest.importorskip("tmu")

from datarepair.variants.features import examples
from datarepair.variants.tm_coalesced import Coalesced

ROWS = [f"20{a}{b}-1{b}-{a}{b}" for a in "0123456789" for b in "0123"]


def test_vectorised_class_sums_equal_tmu_predict():
    alphabet = sorted(set("".join(ROWS)))
    sc = Coalesced(alphabet, clauses=60, maxlit=4, seed=1, epochs=2).fit(ROWS[:30])
    x = sc.enc.matrix(examples(ROWS[30:])[0])
    _, cs = sc.tm.predict(x, return_class_sums=True)
    assert np.array_equal(np.asarray(cs, float), sc.pool.sums(x))
