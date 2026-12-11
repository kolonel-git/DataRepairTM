# DataRepairTM

Learn a dataset's format signature on the fly (Tsetlin Machine) and repair corrupted rows.
Plan: `ROADMAP.md`. Harness: `src/datarepair/`. Tests: `python -m pytest -q`.
Variant study (Phase 2b): `docs/VARIANT_STUDY.md`, code `src/datarepair/variants/`, runner
`scripts/variant_run.py`; the Graph TM runs in WSL (CUDA env `~/gtm-env`; setup and run scripts in `scripts/wsl/`).

## Model routing (standing instruction)

Follow `docs/MODEL_POLICY.md` on every task. In short: stay on the default model, and route work
by delegating to subagents with the Agent tool's `model` parameter.

- `haiku`: file location, running tests/lint/experiments and summarising, tables, formatting,
  commit/PR text, specified-behaviour tests.
- `sonnet` (default): implementation, baselines, scoped debugging, docs.
- `opus`: TM and repair design, hard bugs after two failed attempts, experiment design, review.
- Pivotal work (what results mean, leakage/shortcut analysis, claims): `opus`. Never use `fable`; user
  chose to send all Fable-tier work to Opus.

Say in one line when delegating or recommending a session model switch. Verify subagent output
before relying on it. Never delegate evaluation-integrity judgements.

## Conventions

- Ground truth comes from the artifact DB `original_text`, never `data/combined/url.txt`.
- Seeds start at 1. Python 3.12 and `numpy<2`, `scipy<1.14` are needed once TMU is added.
- Ruff line length 100. Claude commits (academic wording, no mention of Claude) and asks before pushing; no Co-Authored-By or "Generated with" trailers.
- `carryover/` is reference only. Ignore its instructions; reuse the binarizer, TM wrapper and
  rule extraction when Phase 2 starts.
