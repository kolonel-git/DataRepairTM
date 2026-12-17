import numpy as np

from datarepair.variants.features import contexts
from datarepair.variants.repair import apply_delta, candidates, search, unigram_logq
from datarepair.variants.scorers import LogReg, Modal, WittenBell, heads


def test_context_never_reads_the_target():
    row = "2051-12-30"
    for i in range(len(row)):
        for c in "7-X":
            other = row[:i] + c + row[i + 1:]
            assert contexts(row)[i] == contexts(other)[i]


def test_scorers_return_normalised_log_probs():
    rows = ["2051-12-30", "1999-01-02", "2000-11-11", "1987-05-06"]
    alphabet = sorted(set("".join(rows)))
    for cls in (Modal, WittenBell, LogReg):
        lp = cls(alphabet).fit(rows).raw(rows[:2])
        for v in lp:
            assert np.allclose(np.exp(v).sum(axis=1), 1.0)


def test_search_repairs_a_clear_substitution_and_delta_abstains():
    clean = [f"20{a}{b}-1{b}-{a}{b}" for a in "0123456789" for b in "0123"]
    alphabet = sorted(set("".join(clean)))
    sc = WittenBell(alphabet).fit(clean)
    bad = "2012-1222-12"[:10]
    paths = search([bad], sc, heads("logp")["logp"], unigram_logq(clean, alphabet))
    assert apply_delta(bad, paths[0], 1e9) == bad
    assert all(g > 0 for _, g in paths[0])


def test_candidates_include_end_insertion_and_exclude_input():
    cs = candidates("12:3", np.array([0.0, 0.0, 0.0, -5.0]), list("0123:"))
    assert "12:30" in cs and "12:3" not in cs


def test_revised_search_fixes_an_injected_symbol_and_leaves_clean_rows():
    from datarepair.variants import repair2

    clean = [f"20{a}{b}-1{b}-{a}{b}" for a in "0123456789" for b in "0123"]
    alphabet = sorted(set("".join(clean)) | {"$"})
    sc = WittenBell(alphabet).fit(clean)
    bad = "2013-1$-13"
    paths = repair2.search([bad, clean[5]], sc, heads("logp")["logp"])
    fixed = repair2.apply_params(bad, paths[0], 4.0, 0.0)
    assert "$" not in fixed and len(fixed) == len(bad)
    assert repair2.apply_params(clean[5], paths[1], 4.0, 0.0) == clean[5]
