"""Phase 3 (docs/PHASE3_STUDY.md): templates, damage model, search, caching and report."""

import inspect
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

from datarepair.baselines import shape_template
from datarepair.selection import LeakageError
from datarepair.variants import phase3
from datarepair.variants.datasets import make_dataset
from datarepair.variants.scorers import SCORERS, heads
from datarepair.variants.vartemplate import (
    fixed_template,
    learn_var_template,
    template_repair,
    var_template,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import phase3_report as rep
import phase3_run as run


def scored(rows, name="wb_counter", **params):
    alphabet = sorted(set("".join(rows)))
    sc = SCORERS[name](alphabet, **params).fit(rows)
    return phase3.Scored(sc, heads("logp")["logp"])


def toy_rows():
    rows = [f"{a}{b}:{c}{d}" for a in "12" for b in "345" for c in "67" for d in "89"]
    rows[0] = "13:~68"
    rows[5] = "1~4:79"
    return rows


# ------------------------------------------------------------------ templates


def test_fixed_template_equals_shape_template():
    for fmt in ("date", "time", "isbn"):
        ds = make_dataset("db", fmt, "triple", 0.3, 1, "A")
        base = shape_template(ds.rows)
        got = fixed_template(ds.rows)
        assert got.rows == list(base.repaired)
        assert got.flagged == list(base.flagged)
        for out, filled in zip(got.rows, got.filled):
            assert all(f.allows(out[f.pos]) for f in filled)


def test_var_template_conforms_and_repairs():
    rows = [f"{a}.{b}" for a in ("1", "22", "333") for b in ("4", "55", "666")] * 3
    vt = learn_var_template(rows)
    assert all(vt.conforms(r) for r in rows)
    got = var_template([*rows, "22.55x.", "22~55", "22."], teach=rows)
    assert got.flagged[-3:] == [True, True, True]
    assert all(vt.conforms(r) for r in got.rows)
    assert got.rows[-2] == "22.55"  # the delimiter is restored exactly
    assert got.rows[-1] == "22.1" or got.rows[-1].startswith("22.")
    assert var_template(rows).rows == rows
    assert var_template([*rows, "22~55"]) == var_template([*rows, "22~55"])


def test_template_routing():
    with pytest.raises(ValueError):
        template_repair("tinyc", ["x"])


# ------------------------------------------------------------------ damage model and search


def test_no_function_takes_clean_rows():
    for _, fn in inspect.getmembers(phase3, inspect.isfunction):
        assert not {"clean", "original", "originals"} & set(inspect.signature(fn).parameters)


def test_indel_terms_are_local_and_consistent():
    """A deletion's g rescores the neighbour once and drops -log P(a); the reverse insertion
    marginalises the character it introduces, so the two terms sum to -log P(a | context)."""
    rows = toy_rows()
    s = scored(rows)
    checked = 0
    for row in rows[1:]:
        for c in phase3.candidates([row], s)[0]:
            if c.kind != phase3.DEL:
                continue
            p = next((i for i in range(len(c.row)) if c.row[i] != row[i]), len(c.row))
            q = min(p, len(c.row) - 1)
            old = q + 1 if p < len(c.row) else q
            assert c.g == pytest.approx(s.obs(c.row)[q] - s.obs(row)[old] - s.obs(row)[p])
            for d in phase3.candidates([c.row], s)[0]:
                if d.kind == phase3.INS and d.row == row:
                    assert c.g + d.g == pytest.approx(-s.obs(row)[p])
                    checked += 1
    assert checked


def test_substitution_term_marginalises_the_clean_character():
    rows = toy_rows()
    s = scored(rows)
    row = "13:~68"
    for c in phase3.candidates([row], s)[0]:
        if c.kind == phase3.SUB:
            p = next(i for i in range(len(row)) if c.row[i] != row[i])
            lp = s[row][p]
            other = np.log(1.0 - np.exp(lp[c.observed]))
            assert c.g == pytest.approx(other - lp[c.observed], abs=1e-6)
            assert c.row[p] == s.scorer.enc.alphabet[int(np.argmax(
                np.where(np.arange(len(lp)) == c.observed, -np.inf, lp)))]


def test_channel_learns_the_injected_character():
    clean = ["12:34", "56:78"] * 30
    rows = ["12:~34", "5~6:78", "~12:34", "56:7~8", *clean]
    alphabet = sorted(set("".join(rows)))
    # the scorer did not train on the damaged rows
    s = phase3.Scored(SCORERS["wb_counter"](alphabet).fit(clean), heads("logp")["logp"])
    sets = phase3.candidates(rows, s)
    ch = phase3.fit_channel(sets, len(alphabet))
    assert alphabet[int(np.argmax(ch.log_q_ins))] == "~"
    paths = phase3.search_a(rows, s, ch, first=sets)
    assert [phase3.apply_a(r, p, 0.0) for r, p in zip(rows[:4], paths)] == [
        "12:34", "56:78", "12:34", "56:78"]
    assert [phase3.apply_a(r, p, 0.0) for r, p in zip(rows[4:], paths[4:])] == clean


def test_no_symbol_is_hard_coded():
    """Renaming characters within their class renames the edits and nothing else."""
    table = str.maketrans("123456789~:", "912345678^;")
    clean = [f"{a}{b}:{c}{d}" for a in "12" for b in "345" for c in "67" for d in "89"]
    rows = ["13:~68", "1~4:79", "~25:78", "24:6~9", "15:7", "2:68", *clean]
    for name in ("wb_counter", "logreg"):
        out = []
        for train, data in ((clean, rows), ([r.translate(table) for r in clean],
                                            [r.translate(table) for r in rows])):
            # as in the runner, the scorer did not train on the rows it scores
            alphabet = sorted(set("".join(data)))
            s = phase3.Scored(SCORERS[name](alphabet).fit(train), heads("logp")["logp"])
            sets = phase3.candidates(data, s)
            ch = phase3.fit_channel(sets, len(alphabet))
            out.append([phase3.apply_a(r, p, 0.0)
                        for r, p in zip(data, phase3.search_a(data, s, ch, first=sets))])
        assert [r.translate(table) for r in out[0]] == out[1]
        assert out[0][:4] == ["13:68", "14:79", "25:78", "24:69"]  # non-trivial
        assert out[0][6:] == clean


def _synthetic(kind: str, n: int = 50) -> list[str]:
    """Made-up clean rows with random fields (no project data)."""
    import random

    rng = random.Random(1)
    if kind == "date":
        return [f"{rng.randint(1900, 2099)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
                for _ in range(n)]
    return [".".join(str(rng.randint(0, 255)) for _ in range(4)) for _ in range(n)]


@pytest.mark.parametrize("name", ["wb_counter", "logreg"])
@pytest.mark.parametrize("kind", ["date", "ipv4"])
def test_channel_does_not_collapse_on_clean_data(kind, name):
    """Regression (review of D-054): with per-row rates, EM drove r_sub + r_ins + r_del to 1 on
    clean high-entropy rows and pipeline A edited every row at every t. Cross-fitted as in the
    runner, on clean rows only, the damage model must leave most of the probability on 'none'
    and A at the largest threshold must leave clean rows alone."""
    rows = _synthetic(kind)
    alphabet = sorted(set("".join(rows)))
    fold = run.inner_folds(len(rows))
    params = {"logreg": {"C": 1.0}}.get(name, {})
    sc, sets = {}, [None] * len(rows)
    for k in range(run.INNER_FOLDS):
        s = phase3.Scored(SCORERS[name](alphabet, **params).fit(
            [r for r, f in zip(rows, fold) if f != k]), heads("logp")["logp"])
        sc[k] = s
        test = [i for i in range(len(rows)) if fold[i] == k]
        for i, c in zip(test, phase3.candidates([rows[i] for i in test], s)):
            sets[i] = c
    edited = 0
    for k in range(run.INNER_FOLDS):
        ch = phase3.fit_channel([sets[i] for i in range(len(rows)) if fold[i] != k],
                                len(alphabet))
        assert ch.w_none > np.log(0.5)
        test = [i for i in range(len(rows)) if fold[i] == k]
        paths = phase3.search_a([rows[i] for i in test], sc[k], ch, first=[sets[i] for i in test])
        edited += sum(phase3.apply_a(rows[i], p, max(phase3.T_GRID)) != rows[i]
                      for i, p in zip(test, paths))
    assert edited / len(rows) <= 0.1


def test_repair_outputs_do_not_depend_on_clean_rows(monkeypatch):
    """Shuffling the hidden clean rows changes only the evaluation-only ceiling."""
    from datarepair.data import Dataset

    clean = tuple(_synthetic("ipv4"))
    rows = tuple(r.replace(".", "^", 1) if i % 4 == 0 else r for i, r in enumerate(clean))
    out = []
    for c in (clean, tuple(reversed(clean))):
        ds = Dataset("ipv4", "single", 0.3, 1, rows, c, tuple(range(len(rows))), "A")
        monkeypatch.setattr(run, "make_dataset", lambda *a, ds=ds: ds)
        rec = run.run_repair({"mode": "db", "fmt": "ipv4", "level": "single", "rate": 0.3,
                              "seed": 1, "fold": "A", "scorer": "wb_counter", "pools": "unused"})
        out.append(([{k: v for k, v in r.items() if k != "ceiling"} for r in rec["rows"]],
                    rec["channels"]))
    assert out[0] == out[1]


def test_search_limits_and_nesting():
    rows = toy_rows()
    s = scored(rows)
    ch = phase3.fit_channel(phase3.candidates(rows, s), len(s.scorer.enc.alphabet))
    paths = phase3.search_a(rows, s, ch)
    assert all(len(p) <= phase3.MAX_STEPS and all(o > 0 for _, o in p) for p in paths)
    changed = [{i for i, (r, p) in enumerate(zip(rows, paths)) if phase3.apply_a(r, p, t) != r}
               for t in phase3.T_GRID]
    assert all(b <= a for a, b in itertools.pairwise(changed))


def test_fill_b_changes_only_filled_positions():
    rows = toy_rows()
    s = scored(rows)
    t = fixed_template(rows)
    for c in phase3.C_GRID:
        for out, base, filled in zip(phase3.fill_b(rows, t, s, c), t.rows, t.filled):
            doubt = {f.pos: f for f in filled if f.share < c}
            assert len(out) == len(base)
            assert all(a == b or i in doubt for i, (a, b) in enumerate(zip(out, base)))
            assert all(f.allows(out[i]) for i, f in doubt.items())


def test_pool_round_trip(tmp_path):
    from datarepair.variants.tm_coalesced import (
        Coalesced,
        load_pool,
        save_pool,
        scorer_from_pool,
    )

    rows = toy_rows()
    alphabet = sorted(set("".join(rows)))
    params = {"clauses": 50, "maxlit": 4, "seed": 1, "epochs": 2}
    sc = Coalesced(alphabet, **params).fit(rows)
    save_pool(sc.pool, tmp_path / "p.npz")
    again = scorer_from_pool(alphabet, params, load_pool(tmp_path / "p.npz"))
    assert again.T == sc.T
    np.testing.assert_array_equal(again.raw_ctxs(rows), sc.raw_ctxs(rows))


# ------------------------------------------------------------------ runner


def test_run_repair_record_and_out_of_fold(monkeypatch):
    seen = []

    def spy(cand_sets, n):
        seen.append(len(cand_sets))
        return real(cand_sets, n)

    real = phase3.fit_channel
    monkeypatch.setattr(phase3, "fit_channel", spy)
    t = {"mode": "db", "fmt": "time", "level": "single", "rate": 0.3, "seed": 1, "fold": "A",
         "scorer": "wb_counter", "pools": "unused"}
    rec = run.run_repair(t)
    assert len(rec["rows"]) == 50 and seen == [40] * 5  # a fold's channel never sees its rows
    assert set(rec["rows"][0]["b"]) == {"0.5", "0.8", "1.01"}
    systems = rep.build_systems([rec])
    assert len(systems) == 14 and len(systems["template"]) == 50
    for t_, o in zip(rec["rows"], rep.outputs(rec, "A+T", 0.0)):
        assert t_["flagged"] or o == t_["input"]


# ------------------------------------------------------------------ report


def test_rank_is_a_total_order():
    pool = rep.reference_pool()
    assert len(pool) == 40 and len({rep.rank(n) for n in pool}) == 40
    assert "clean-template ceiling" not in pool
    order = sorted(["modal|A|0", "modal|A|8", "modal|A+T|0", "modal|B|1.01", "modal|B|0.5",
                    "template"], key=rep.rank)
    assert order == ["template", "modal|B|0.5", "modal|B|1.01", "modal|A+T|0", "modal|A|8",
                     "modal|A|0"]


def _rows(correct_bad, damaged=False, fold=("A", "B"), level=("single", "double", "triple")):
    ds = {f: make_dataset("db", "date", "single", 0.3, 1, f) for f in fold}
    out = []
    for f, d in ds.items():
        for lv in level:
            for i, (row, clean) in enumerate(zip(d.rows, d.clean)):
                bad = row != clean
                ok = correct_bad(i) if bad else not damaged
                out.append({"fmt": "date", "level": lv, "mode": "db", "fold": f,
                            "original": clean, "input": row, "output": clean if ok else row,
                            "corrupted": bad, "correct": ok, "flagged": bad, "loc_tp": 0,
                            "loc_fp": 0, "loc_fn": 0, "rate": 0.3, "seed": 1})
    return out


def _many(correct_bad, **kw):
    """The same outcome on every format, so the damage bound has enough originals."""
    base = _rows(correct_bad, **kw)
    return [{**r, "fmt": f} for f in ("date", "time", "isbn", "url", "ipv4", "ipv6")
            for r in base]


def test_labels():
    good, bad = _many(lambda i: True), _many(lambda i: False)
    assert rep.label(rep.compare(good, bad, 200)).startswith("Superior, floor")
    assert rep.label(rep.compare(good, good, 200)) == "Match"
    assert rep.label(rep.compare(bad, good, 200)) == "Fail (inferior)"
    assert rep.label(rep.compare(_many(lambda i: True, damaged=True), bad, 200)) == "Fail (damage)"


def test_selection_is_dev_only_and_reference_can_mix():
    systems = {"modal|A|0": _rows(lambda i: True, fold=("A",)) + _rows(lambda i: False,
                                                                       fold=("B",)),
               "modal|A|1": _rows(lambda i: False, fold=("A",)) + _rows(lambda i: True,
                                                                        fold=("B",))}
    choice = {f: rep.choose(systems, list(systems), f) for f in ("A", "B")}
    assert choice == {"A": "modal|A|0", "B": "modal|A|1"}
    crossed = rep.crossed(systems, choice)
    assert not any(r["correct"] for r in crossed if r["corrupted"])
    leaked = [{**r, "fold": "A"} for r in _rows(lambda i: True, fold=("B",))]
    with pytest.raises(LeakageError):
        rep.choose({"modal|A|0": leaked}, ["modal|A|0"], "A")


def test_gate_pass_and_fail():
    good, bad = _rows(lambda i: True), _rows(lambda i: False)
    systems = {n: bad for n in rep.reference_pool()}
    systems["template"] = good
    assert not any(v["passes"] for v in rep.gate(systems)["pipes"].values())
    systems["logreg|B|0.5"] = good
    g = rep.gate(systems)
    assert [p for p, v in g["pipes"].items() if v["passes"]] == ["B"]
