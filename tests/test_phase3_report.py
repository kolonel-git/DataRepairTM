"""Phase 3 report, templates and resume, beyond tests/test_phase3.py."""

import json
import sys
from pathlib import Path

from datarepair.variants.datasets import make_dataset
from datarepair.variants.vartemplate import fixed_template, learn_var_template, var_template

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import phase3_report as rep
import phase3_run as run


def test_optional_slot_is_skipped_at_no_cost():
    teach = ["1.22", "333.4", "55.666"] * 5
    got = var_template(["22~55"], teach=teach)
    assert learn_var_template(teach).conforms(got.rows[0])
    assert got.rows == ["22.55"]


def test_b_with_no_doubtful_position_equals_template():
    from datarepair.variants import phase3
    from datarepair.variants.scorers import SCORERS, heads

    ds = make_dataset("db", "date", "single", 0.3, 1, "A")
    rows = list(ds.rows)
    scorer = SCORERS["wb_counter"](sorted(set("".join(rows)))).fit(rows)
    t = fixed_template(rows)
    assert phase3.fill_b(rows, t, phase3.Scored(scorer, heads("logp")["logp"]), 0.0) == t.rows


def test_a_plus_t_equals_a_on_flagged_rows():
    rec = {"rows": [{"input": "x", "path": [("y", 3.0)], "flagged": True},
                    {"input": "x", "path": [("y", 3.0)], "flagged": False}]}
    assert rep.outputs(rec, "A", 0.0) == ["y", "y"]
    assert rep.outputs(rec, "A+T", 0.0) == ["y", "x"]


def test_a_cut_off_last_line_is_dropped(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text(json.dumps({"a": 1}) + '\n{"a": ', encoding="utf-8")
    assert run.read_jsonl(path) == [{"a": 1}]
    assert path.read_text(encoding="utf-8") == '{"a": 1}\n'


def test_report_stops_at_the_gate(monkeypatch, capsys):
    bad = {"passing": {"A": [], "B": ["B"]}}
    monkeypatch.setattr(rep, "build_systems", lambda *a, **k: {})
    monkeypatch.setattr(rep, "report_gate", lambda systems: bad)
    assert rep.report([]) == "Fail (gate)"
    assert "**Outcome: Fail (gate)**" in capsys.readouterr().out
