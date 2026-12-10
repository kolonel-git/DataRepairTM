import math

from datarepair.data import make_dataset
from datarepair.metrics import evaluate
from datarepair.probes import PROBES, probe_position_support, probe_symbol_or_length
from datarepair.runner import METHODS


def test_probes_are_detection_only():
    ds = make_dataset("date", "triple", 0.3, seed=1)
    for name, probe in PROBES.items():
        out = probe(ds.rows)
        assert list(out.repaired) == list(ds.rows), name
        assert len(out.flagged) == len(ds.rows)
        assert out.suspects is None


def test_probes_are_not_baselines():
    assert not set(PROBES) & set(METHODS)
    assert all(name.startswith("probe_") for name in PROBES)


def test_symbol_or_length_equals_template_detection():
    ds = make_dataset("isbn", "double", 0.5, seed=2)
    assert list(probe_symbol_or_length(ds.rows).flagged) == list(
        METHODS["shape_template"](ds.rows).flagged
    )


def test_position_support_flags_rare_character_leave_one_out():
    rows = ["2015-01-10"] * 60 + ["2016-01-10"] * 40 + ["2015-0!-10"]
    flags = probe_position_support(rows).flagged
    assert flags[-1] and not any(flags[:-1])
    # a character seen only in this row has zero leave-one-out support
    assert probe_position_support(["ab"] * 10 + ["ax"]).flagged[-1]


def test_new_metrics():
    ds = make_dataset("date", "single", 0.3, seed=1)
    floor = evaluate(ds, list(ds.rows))
    assert floor["valid_rate_corrupted"] == 0.0
    assert math.isclose(floor["row_accuracy"], 0.7)
    oracle = evaluate(ds, list(ds.clean))
    assert oracle["valid_rate_corrupted"] == 1.0 and oracle["row_accuracy"] == 1.0
