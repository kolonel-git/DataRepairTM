# Carry-over kit (CodeLangTM -> corrupted-data salvage with Tsetlin Machines)

Copied from CodeLangTM. Nothing here is edited; the originals stay in `src/`, `tests/`, `docs/`.
Copy this whole folder into the new project, then delete what you do not need.

## `core/` - drop-in, self-contained
Depend only on each other plus numpy / scipy / scikit-learn (and TMU for training).
Verified: with the package renamed, `test_features.py` + `test_model.py` pass (48 tests).

| File | What it gives you | Change for the new task |
|---|---|---|
| `features.py` | `Binarizer` (sklearn transformer: text -> 0/1 feature rows, per-class feature selection, fast lookup tables), `expand_literals` | Replace n-gram candidates with your own feature generator (fields, byte patterns, formats). Keep selection + literal layout. |
| `model.py` | `TMLanguageClassifier` (sklearn estimator over TMU, `fit`/`partial_fit`), `TMState` (TMU-free NumPy inference, exact same class sums), JSON model file `codelangtm.tm/1`, `TrainedModel` | Rename class/format string. "Language" = any class label. |
| `rules.py` | Clause -> readable rule, per-clause stats, `explain_snippet`, signatures, overlap, cross-seed stability, formation replay | Relabel "language"/"snippet"; logic is label-agnostic. |
| `tests/` | `test_features.py`, `test_model.py` | Update imports. |

Import chain: `rules -> model -> features`. All use relative imports.

## `reference/` - adapt, not drop-in
Import project-specific modules (`data.py` Snippet schema, `baselines.py`, `audit.py`). Read for the pattern, copy functions out.

| File | Pattern worth stealing |
|---|---|
| `diagnostics.py` | Out-of-fold probabilities + confident learning (find suspect labels) + shortcut probe. Closest to "detect corrupted rows". |
| `dedup.py` | Shingle + MinHash near-duplicate removal. |
| `splits.py` | Group-aware stable hash split + group k-fold (no source in both train and test). |
| `config.py` | YAML experiment configs -> frozen dataclasses + config hash. |
| `curves.py` | TM training curves on CV folds; picks `epochs` on CV only. |
| `tm_results.py` | TM vs baselines over seeds, corrected paired t-test, canonical (median-CV) seed. |
| `resources.py` | Fresh-process fit/predict time, memory, model size. |
| `baselines.py` | Classical baselines on the same features and folds. |
| `data.py`, `audit.py` | Schema + JSONL I/O, dataset audit. Only as examples. |
| `tests/` | Tests for the above (need the original package to run). |

## `configs/`
`tm.yaml` (TM settings, seeds, curve rules), `baselines.yaml`, `ablations.yaml`. Show the config shape and the frozen-before-test discipline.

## `docs/`
- `architecture.md` - pipeline, Binarizer, TMU 0.8.3 facts, model-file format, install notes. **Read first.**
- `concepts.md` - plain-language glossary (clause, literal, T, s, class sum, CV, leakage...).
- `issues-and-fixes.md` - every TMU/NumPy/Windows pitfall hit and how it was fixed.
- `roadmap.md` - project Principles (portfolio then research, multi-seed, paired tests).
- `analysis-plan-v6.md` - example of a frozen pre-registered analysis plan.

## `pyproject.codelangtm.toml`
Dependency pins that work: `tm = ["tmu", "numpy<2", "scipy<1.14"]`, Python 3.12, ruff line length 100.

## Install in the new project
```bash
uv add scikit-learn scipy pyyaml
uv add "tmu" "numpy<2" "scipy<1.14"   # TMU needs a C compiler; builds natively on Windows
```

## Known traps (details in `docs/issues-and-fixes.md`)
- TMU seed `0` hangs. Use seeds >= 1.
- TMU 0.8.x breaks on NumPy 2: pin `numpy<2`, `scipy<1.14`.
- `X` must be `uint32`; TMU adds the negated literals itself.
- `fit()` runs one epoch; state persists across calls.
- Empty clauses never fire at prediction.
- Supervised: needs labels. For salvage, generate labels by corrupting clean data on purpose.
