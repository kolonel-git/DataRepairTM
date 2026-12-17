"""Fresh-format test (docs/FRESH_FORMAT_STUDY.md). The report is tested on synthetic records."""

import hashlib
import sys
from pathlib import Path

import pytest

from datarepair.data import LEVELS
from datarepair.splits import SPLIT_FILE, compute_split, load_split, make_fold_dataset
from datarepair.variants.analysis import cluster
from datarepair.variants.datasets import make_dataset, pairs
from datarepair.variants.fresh import (
    FRESH_FORMATS,
    compute_fresh_split,
    hard_pairs_from,
    load_fresh_split,
    load_originals,
)
from datarepair.variants.hardmode import hard_pairs
from datarepair.variants.scorers import FRESH_KAPPAS, heads

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fresh_report as fr

# SHA-256 of hard_pairs("date", level) before the fresh-format code was added.
DATE_HARD = {
    "single": "648c5c0995e5647a94b221922e5b55591a68b08ce76ca2fdee6d8689ca8ba169",
    "double": "a81c12e3ff88ce5822bdcfe1aa60991f66538c7ffc7b384ebf7de89080d01b47",
    "triple": "6b6ef878aec71e7dc6ef4204932ae422c01fcdb6ed063373b34597a9906eafed",
}


def test_loader_numeric_order_and_no_stripping():
    for fmt in FRESH_FORMATS:
        o = load_originals(fmt)
        assert len(o) == 100 and len(set(o)) == 100
    tinyc = load_originals("tinyc")
    root = Path(__file__).resolve().parents[1] / "data" / "betaMax-paper-Lisensed"
    second = (root / "original_files" / "tinyc_data" / "original_2.c").read_bytes()
    assert tinyc[1] == second.decode("utf-8")
    assert sum("\n" in o for o in tinyc) == 1


def test_split_balanced_stable_and_old_split_untouched():
    before = SPLIT_FILE.read_bytes()
    split = load_fresh_split()
    assert split == compute_fresh_split()
    for fmt in FRESH_FORMATS:
        assert split[fmt] == compute_split(load_originals(fmt)[::-1])
        assert sorted(split[fmt].values()) == ["A"] * 50 + ["B"] * 50
    assert set(load_split()) >= {"date", "url"} and not set(load_split()) & set(FRESH_FORMATS)
    assert SPLIT_FILE.read_bytes() == before


def test_hard_mode_fresh():
    for fmt in FRESH_FORMATS:
        alphabet = set("".join(load_originals(fmt)))
        for level in LEVELS:
            ps = hard_pairs_from(fmt, level)
            assert ps == hard_pairs_from.__wrapped__(fmt, level)
            assert [o for o, _ in ps] == load_originals(fmt)
            assert all(m != o and set(m) <= alphabet for o, m in ps)


def test_hard_mode_of_dev_format_unchanged():
    for level in LEVELS:
        got = hashlib.sha256(repr(hard_pairs("date", level)).encode()).hexdigest()
        assert got == DATE_HARD[level]


def test_fresh_datasets():
    for fmt in FRESH_FORMATS:
        a = make_dataset("hard", fmt, "double", 0.3, 1, "A")
        b = make_dataset("hard", fmt, "double", 0.3, 1, "B")
        assert not set(a.clean) & set(b.clean)
        assert set(a.clean) | set(b.clean) == set(load_originals(fmt))
        assert len(a.rows) == 50 and sum(r != c for r, c in zip(a.rows, a.clean)) == 15
    with pytest.raises(ValueError):
        pairs("db", "tinyc", "single")
    assert make_dataset("db", "url", "single", 0.3, 1, "A") == make_fold_dataset(
        "url", "single", 0.3, 1, "A")


def test_heads():
    base = ["softmax_k0.05", "softmax_k0.1", "softmax_k0.25", "softmax_k0.5", "softmax_k1",
            "helin"]
    assert list(heads("sums", 400)) == base
    fresh = heads("sums", 400, FRESH_KAPPAS)
    assert list(fresh) == base[:-1] + ["softmax_k2", "softmax_k4", "helin"]


# ------------------------------------------------------------------ report


def _record(scorer, config, fmt, level, seed, fold, losses):
    """`losses`: head name -> per-character log-loss, the same for every row of the fold."""
    out = {}
    for head, ll in losses.items():
        rows = []
        for i in range(8):
            row = {"id": i, "original": f"{fold}{i}", "ll": ll * (10 + i), "n": 10 + i,
                   "top1": 5}
            for ct in ("digit", "letter", "other"):
                row.update({f"ll_{ct}": 0.0, f"n_{ct}": 0, f"top1_{ct}": 0})
            rows.append(row)
        out[head] = {"rows": rows, "ece": [[10.0, 5.0, 5.0]] + [[0.0, 0.0, 0.0]] * 14}
    return {"stage": "g1", "scorer": scorer, "config": config, "head": "all", "mode": "hard",
            "fmt": fmt, "level": level, "rate": 0.3, "seed": seed, "fold": fold, "heads": out,
            "fit_seconds": 1.0, "seconds": 1.0, "model_size": None}


def _records(tm_loss, context_loss=1.0, tm_seed_offsets=(0.0, 0.0, 0.0)):
    """`tm_loss`: format -> TM log-loss; modal is at 2.0."""
    out = []
    for fmt in FRESH_FORMATS:
        for level, seed, fold in sorted(fr.DATASETS):
            for c, extra in (("alpha0.1", 0.0), ("alpha1", 0.1)):
                out.append(_record("modal", c, fmt, level, seed, fold, {"logp": 2.0 + extra}))
            out.append(_record("wb_counter", "default", fmt, level, seed, fold,
                               {"logp": context_loss + 0.2}))
            for c, extra in (("C0.1", 0.1), ("C1", 0.0), ("C10", 0.2)):
                out.append(_record("logreg", c, fmt, level, seed, fold,
                                   {"logp": context_loss + extra}))
            for sd, off in zip((1, 2, 3), tm_seed_offsets):
                ll = tm_loss[fmt] + off
                out.append(_record(fr.TM, f"{fr.TM_CONFIG}_seed{sd}", fmt, level, seed, fold,
                                   {**{f"softmax_k{k:g}": ll + (0.0 if k == 1 else 0.5 + k / 100)
                                       for k in FRESH_KAPPAS}, "helin": 0.0}))
    return out


@pytest.mark.parametrize("tm, label", [
    ({"json_small": 0.5, "tinyc": 0.5}, "Pass"),
    ({"json_small": 0.5, "tinyc": 1.5}, "Fail"),
    ({"json_small": 0.5, "tinyc": 1.0}, "Inconclusive"),
])
def test_report_outcomes(tm, label, capsys):
    assert fr.report_g1(fr.prepare(_records(tm)), (1, 2, 3)) == label
    assert f"**Outcome: {label}**" in capsys.readouterr().out


def test_report_not_testable_without_tm_records(capsys):
    recs = [t for t in _records({"json_small": 0.5, "tinyc": 0.5}, context_loss=2.5)
            if t["scorer"] != fr.TM]
    assert fr.report_g1(fr.prepare(recs), (1, 2, 3)) == "Not testable"


def test_report_refuses_missing_datasets():
    recs = _records({"json_small": 0.5, "tinyc": 0.5})
    with pytest.raises(ValueError):
        fr.report_g1(fr.prepare(recs[:-1]), (1, 2, 3))


def test_selection_reads_dev_fold_only():
    tasks = fr.prepare(_records({"json_small": 0.5, "tinyc": 0.5}))
    before, _ = fr.select_format([t for t in tasks if t["fmt"] == "tinyc"],
                                 (*fr.COMPARATORS, fr.TM))
    for t in tasks:
        if t["fold"] == "B":
            for head in t["heads"].values():
                for r in head["rows"]:
                    r["ll"] = 99.0 if t["config"] in ("alpha0.1", "C1") else 0.0
    after, _ = fr.select_format([t for t in tasks if t["fmt"] == "tinyc"],
                                (*fr.COMPARATORS, fr.TM))
    assert all(after[s]["A"] == before[s]["A"] for s in before)


def test_seed_pooling_is_mean_of_seeds(capsys):
    tasks = fr.prepare(_records({"json_small": 0.5, "tinyc": 0.5},
                                tm_seed_offsets=(0.0, 0.1, 0.2)))
    gate = fr.g0(tasks, "tinyc")
    pooled = fr.analyse_tm(tasks, "tinyc", gate)
    values = cluster(pooled["recs"])
    assert all(v == pytest.approx(0.6) for v in values.values())


def test_cross_fitting_direction():
    tasks = fr.prepare(_records({"json_small": 0.5, "tinyc": 0.5}))
    tasks = [t for t in tasks if t["fmt"] == "tinyc" and t["scorer"] == "logreg"]
    for t in tasks:  # C10 is best on fold B only, so the folds choose differently
        if t["fold"] == "B" and t["config"] == "C10":
            for r in t["heads"]["logp"]["rows"]:
                r["ll"] = 0.1 * r["n"]
    choice, _ = fr.select_format(tasks, ("logreg",))
    assert (choice["logreg"]["A"][0], choice["logreg"]["B"][0]) == ("C1", "C10")
    recs = fr.crossed(tasks, choice, dict.fromkeys(("A", "B"), "logreg"))
    per_fold = {f: {r["ll"] / r["n"] for r in recs if r["fold"] == f} for f in ("A", "B")}
    # fold B is scored with A's choice (C1, 1.0), fold A with B's choice (C10, 1.2)
    for fold, want in (("B", 1.0), ("A", 1.2)):
        assert per_fold[fold] and all(v == pytest.approx(want) for v in per_fold[fold])


def test_report_refuses_unregistered_records():
    recs = _records({"json_small": 0.5, "tinyc": 0.5})
    with pytest.raises(ValueError):
        fr.prepare([{**recs[0], "seed": 4}])
    tm = next(t for t in recs if t["scorer"] == fr.TM)
    with pytest.raises(ValueError):
        fr.prepare([{**tm, "heads": {"softmax_k1": tm["heads"]["softmax_k1"]}}])
