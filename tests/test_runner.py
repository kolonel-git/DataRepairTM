import math

from datarepair.api import Repair
from datarepair.runner import METHODS, main, run_grid, summarise, write_csv

FLOOR = {"do_nothing": METHODS["do_nothing"]}


def test_grid_size_and_keys():
    res = run_grid(FLOOR, ["date", "time"], ["single"], [0.1, 0.3], [1, 2, 3])
    assert len(res) == 2 * 1 * 2 * 3
    assert {r["seed"] for r in res} == {1, 2, 3}


def test_do_nothing_floor_over_grid():
    res = run_grid(FLOOR, ["date"], ["single", "double"], [0.1, 0.5], [1, 2])
    assert all(r["detect_recall"] == 0.0 and r["repair_exact"] == 0.0 for r in res)
    assert all(r["damage_rate"] == 0.0 for r in res)
    # valid_rate of do-nothing is exactly the clean fraction
    assert all(math.isclose(r["valid_rate"], 1 - r["rate"]) for r in res)


def test_methods_see_only_rows_and_are_scored_on_shared_data():
    seen = []

    def spy(rows):
        seen.append(tuple(rows))
        return Repair(list(rows))

    run_grid({"a": spy, "b": spy}, ["date"], ["single"], [0.3], [1])
    assert len(seen) == 2 and seen[0] == seen[1]


def test_summarise_means_and_std():
    res = run_grid(FLOOR, ["date"], ["single"], [0.3], [1, 2, 3])
    s = summarise(res)
    assert len(s) == 1 and s[0]["n_seeds"] == 3
    assert s[0]["detect_f1_mean"] == 0.0 and s[0]["detect_f1_std"] == 0.0


def test_cli_writes_csvs(tmp_path):
    main(["--formats", "date", "--levels", "single", "--rates", "0.3", "--seeds", "1", "2",
          "--methods", "do_nothing", "--out", str(tmp_path)])
    assert (tmp_path / "runs.csv").read_text().count("\n") == 3
    assert (tmp_path / "summary.csv").exists()


def test_write_csv_rejects_empty(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        write_csv([], tmp_path / "x.csv")
