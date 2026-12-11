import numpy as np

from datarepair.variants.scorers import heads


def test_helin_score_matches_formula_and_normalises():
    T = 100.0
    v = np.array([[150.0, 0.0, -40.0], [-500.0, -500.0, 20.0]])
    lp = heads("sums", T)["helin"](v)
    p = (1 + np.clip(v, -T, T) / T) / 2
    p = np.maximum(p, 1e-6)
    assert np.allclose(np.exp(lp), p / p.sum(axis=1, keepdims=True))
    assert np.allclose(np.exp(lp).sum(axis=1), 1.0)


def test_helin_saturates_where_softmax_does_not():
    T = 10.0
    v = np.array([[30.0, 12.0, 0.0]])
    h = np.exp(heads("sums", T)["helin"](v))[0]
    s = np.exp(heads("sums", T)["softmax_k0.25"](v))[0]
    assert np.isclose(h[0], h[1])  # both clipped at T: tie
    assert s[0] > s[1]
