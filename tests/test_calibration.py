"""Calibration test (docs/CALIBRATION_STUDY.md)."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from datarepair.data import LEVELS, Dataset
from datarepair.metrics import row_outcomes
from datarepair.variants import calibration, phase3
from datarepair.variants.datasets import make_dataset

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import calib_report as cal
import phase3_run as run

TASK = {"mode": "db", "fmt": "ipv4", "level": "single", "rate": 0.3, "seed": 1, "fold": "A",
        "scorer": "wb_counter", "pools": "unused"}


def _rows():
    rng = np.random.default_rng(1)
    clean = tuple(".".join(str(rng.integers(0, 256)) for _ in range(4)) for _ in range(50))
    rows = tuple(r.replace(".", "^", 1) if i % 4 == 0 else r for i, r in enumerate(clean))
    return rows, clean


def _repair(monkeypatch, rows, clean, **extra):
    ds = Dataset("ipv4", "single", 0.3, 1, rows, clean, tuple(range(len(rows))), "A")
    monkeypatch.setattr(run, "make_dataset", lambda *a: ds)
    return run.run_repair({**TASK, **extra})


def _logp(n=2000, c=6, sharp=3.0, noise=0.0, seed=1):
    """Log-probabilities and characters drawn from them sharpened, a share replaced at random."""
    rng = np.random.default_rng(seed)
    logp = calibration.apply(rng.normal(size=(n, c)), 1.0)
    p = np.exp(calibration.apply(logp, 1.0 / sharp))
    y = np.array([rng.choice(c, p=row) for row in p])
    hit = rng.random(n) < noise
    y[hit] = rng.integers(0, c, hit.sum())
    return logp, y


def test_m0_equals_phase3(monkeypatch):
    rows, clean = _rows()
    old = _repair(monkeypatch, rows, clean)
    new = _repair(monkeypatch, rows, clean, calib="M0")
    keys = ("input", "path", "first", "template", "flagged")
    assert [[r[k] for k in keys] for r in new["rows"]] == [[r[k] for k in keys]
                                                          for r in old["rows"]]
    assert new["channels"] == old["channels"]
    assert new["taus"] == [1.0] * 5 and new["rows"][0]["b"] == {}


def test_calibration_and_outputs_ignore_the_clean_rows(monkeypatch):
    rows, clean = _rows()
    out = [_repair(monkeypatch, rows, c, calib="M2") for c in (clean, clean[::-1])]
    assert out[0]["taus"] == out[1]["taus"] and out[0]["eps"] == out[1]["eps"]
    assert out[0]["channels"] == out[1]["channels"]
    assert [r["path"] for r in out[0]["rows"]] == [r["path"] for r in out[1]["rows"]]


def test_no_fold_calibrates_on_itself(monkeypatch):
    rows, clean = _rows()
    seen = []
    monkeypatch.setattr(calibration, "fit",
                        lambda v, logp, obs, n: seen.append((len(logp), len(obs))) or (0.5, 0.0))
    _repair(monkeypatch, rows, clean, calib="M1")
    fold = run.inner_folds(len(rows))
    total = sum(map(len, rows))
    own = [total - sum(len(r) for r, f in zip(rows, fold) if f == k) for k in range(5)]
    assert seen == [(n, n) for n in own]


def test_renaming_characters_renames_the_edits(monkeypatch):
    rows, clean = _rows()
    table = str.maketrans("123456789^.", "912345678~:")
    moved = tuple(r.translate(table) for r in rows)
    a = _repair(monkeypatch, rows, clean, calib="M1")
    b = _repair(monkeypatch, moved, tuple(r.translate(table) for r in clean), calib="M1")
    assert a["taus"] == pytest.approx(b["taus"])
    same = sum([[s.translate(table) for s, _ in x["path"]] == [s for s, _ in y["path"]]
                for x, y in zip(a["rows"], b["rows"])])
    assert same >= 0.9 * len(rows)  # argmax ties break by alphabet order


def test_temperature_keeps_the_top_choice():
    logp, _ = _logp()
    for tau in calibration.TAU_GRID:
        np.testing.assert_array_equal(calibration.apply(logp, tau).argmax(1), logp.argmax(1))


def test_fit_recovers_sharpening_and_m2_resists_damage():
    logp, y = _logp(sharp=4.0)
    assert calibration.fit_m1(logp, y)[0] == pytest.approx(0.25, rel=0.2)
    logp, y = _logp(sharp=4.0, noise=0.15)
    m1, m2 = calibration.fit_m1(logp, y)[0], calibration.fit_m2(logp, y, logp.shape[1])
    assert m2[0] < m1 and m2[1] > 0


def test_rank_orders_ties_conservatively():
    order = ["template", "cotm|B|0.5", "cotm|A+T|8", "cotm|A+T|8|M1", "cotm|A+T|8|M2",
             "cotm|A+T|0", "cotm|A|8"]
    shuffled = order[3:] + order[:3]
    assert sorted(shuffled, key=cal.rank) == order
    assert len(cal.names("cotm")) == 13 + 20
    assert len(cal.reference_pool()) == 100


def _identity_systems():
    base = {}
    for level in LEVELS:
        for fold in ("A", "B"):
            ds = make_dataset("db", "date", level, 0.3, 1, fold)
            base.setdefault("x", []).extend(
                {**r, "mode": "db"} for r in row_outcomes(ds, list(ds.rows)))
    return {n: base["x"] for n in [*cal.reference_pool(), *cal.names("cotm")]}


def test_dev_report_never_cross_fits(monkeypatch, capsys):
    def forbidden(*a, **k):
        raise AssertionError("cross-fitted records read")

    monkeypatch.setattr(cal.p3, "crossed", forbidden)
    assert cal.dev_report(_identity_systems(), []) == "pass"
    assert "Stage 1: pass" in capsys.readouterr().out


def test_dev_report_fails_without_a_passing_pipeline(monkeypatch, capsys):
    real = cal.gate

    def none_passes(systems):
        g = real(systems)
        return {**g, "passing": {"A": [], "B": []}}

    monkeypatch.setattr(cal, "gate", none_passes)
    assert cal.dev_report(_identity_systems(), []) == "Fail (dev)"


@pytest.mark.parametrize("seed", [2, 3, 4])
def test_m2_is_never_flatter_than_m1(seed):
    logp, y = _logp(sharp=2.0, noise=0.05 * (seed - 2), seed=seed)
    assert calibration.fit_m2(logp, y, logp.shape[1])[0] <= calibration.fit_m1(logp, y)[0]


def test_stage2_refuses_after_a_failed_stop_rule(monkeypatch):
    monkeypatch.setattr(cal, "select_all", lambda s: ({"reference": {}}, {}))
    monkeypatch.setattr(cal, "stop_rule_s1", lambda *a: {"A": {"pass": False}})
    with pytest.raises(SystemExit):
        cal.stage2({})


@pytest.mark.parametrize(("name", "extra"), [
    ("wb_counter", {}),
    ("wb_counter_M0", {"calib": "M0"}),
    ("cotm_M1_from-logreg", {"calib": "M1", "channel_from": "logreg"}),
])
def test_load_checks_what_a_record_is(tmp_path, name, extra):
    scorer = "cotm" if name.startswith("cotm") else "wb_counter"
    rec = {k: TASK[k] for k in ("mode", "fmt", "level", "rate", "seed", "fold")}
    rec |= {"scorer": scorer, **extra}
    (tmp_path / f"repair_{name}.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    want = {run.dataset_key(rec)}
    assert cal.load(tmp_path, name, want) == [rec]
    (tmp_path / f"repair_{name}.jsonl").write_text(
        json.dumps({**rec, "calib": "M2"}) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="another run"):
        cal.load(tmp_path, name, want)


def test_code_check_spots_a_changed_path(monkeypatch):
    rows, clean = _rows()
    a = _repair(monkeypatch, rows, clean)
    b = {**a, "rows": [{**a["rows"][0], "path": [("zz", 1.0)]}, *a["rows"][1:]]}
    assert cal.same_as_phase3([a], [a]) == []
    assert len(cal.same_as_phase3([b], [a])) == 1
    assert phase3.T_GRID[0] == 0.0
