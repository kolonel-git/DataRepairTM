# Handoff prompt (paste into the new project's first Claude Code session)

Copy everything below the line. Put the `carryover/` folder in the new project root first.

---

I am starting a new project: **salvaging and cleaning corrupted data using Tsetlin Machines (TMs)**. Goal: a TM that learns patterns quickly (small data, fast training) and uses them to detect corruption and repair or recover the data, with human-readable rules explaining every decision.

I copied a `carryover/` folder from an earlier project, **CodeLangTM**, which classified a code snippet's programming language with a TM (TMU library) and human-readable AND-rules. Treat it as a toolkit and a set of lessons, not as the new project's design. Read `carryover/README.md` and `carryover/docs/architecture.md` first, then skim the rest.

## What the old project was
- Input: code snippet. Features: ~500 binary character n-gram "present / absent" features chosen per class (`class_balanced` selection). Literals = features + their negations.
- Model: multi-class TM, 400 clauses per class, 50 epochs. Clause = AND of literals; weight sign = votes for / against its class; highest class sum wins.
- Output saved as one JSON model file; prediction needs only NumPy (no TMU). Every prediction can be traced to the exact clauses that fired.
- Evaluation: repo-grouped splits (no leakage), 5-fold CV for all choices, 5 seeds with spread, corrected paired t-tests vs classical baselines, test scored once.

## What is in `carryover/`
- `core/` (drop-in, tests pass): `features.py` (`Binarizer`, `expand_literals`), `model.py` (`TMLanguageClassifier` over TMU, `TMState` NumPy inference, JSON model file, `TrainedModel`), `rules.py` (clause -> readable rule, per-clause stats, `explain_snippet`, signatures, stability, formation replay). Import chain `rules -> model -> features`, relative imports, label-agnostic apart from naming ("language", "snippet").
- `reference/` (adapt, do not import blindly): `diagnostics.py` (out-of-fold probabilities + confident learning to find suspect labels, shortcut probe), `dedup.py` (shingle/MinHash near-duplicates), `splits.py` (group-aware stable split), `config.py`, `curves.py`, `tm_results.py`, `resources.py`, `baselines.py`, `data.py`, `audit.py`, and their tests. They depend on the old `Snippet` schema; copy the ideas.
- `configs/`: `tm.yaml`, `baselines.yaml`, `ablations.yaml`.
- `docs/`: `architecture.md` (read first), `concepts.md` (TM glossary), `issues-and-fixes.md` (all pitfalls), `roadmap.md` (principles), `analysis-plan-v6.md` (example frozen analysis plan).
- `pyproject.codelangtm.toml`: working dependency pins.

## Hard constraints and traps (all verified in the old project)
- TMU seed must be >= 1 (seed 0 hangs).
- TMU 0.8.x breaks on NumPy 2: pin `numpy<2`, `scipy<1.14`. Python 3.12. TMU compiles a C extension (works natively on Windows).
- TMU `X` must be `uint32`; TMU adds negated literals itself (literal `j < M` = feature j, `M + j` = NOT feature j).
- `fit()` runs one epoch; state persists. Use `partial_fit`-style loops for epoch curves.
- Empty clauses never fire at prediction; a NumPy re-implementation of the clause logic matches TMU's class sums exactly.
- `number_of_clauses` is per class; first half of clauses start as "for" (+1), second half "against" (-1).
- Training is deterministic per seed.
- Label-aware feature selection and any tuning must happen inside CV folds on training data only.

## Important honesty point about the new goal
The old TM is **supervised**: it needed labelled examples (thousands) and ~50 epochs. It does not learn "with no prior data". For salvage, labels must come from somewhere. Likely options, to decide together:
1. Corrupt clean records on purpose (synthetic corruption, with realistic corruption models) and train corrupted -> clean / corruption-type. Needs some clean data, and the corruption model must match reality or the model learns the generator (use a shortcut probe like `diagnostics.shortcut_probe`).
2. Self-supervised masking: hide parts of clean data and predict them.
3. Weak labels from the corrupted data itself (consistency checks, redundancy, majority patterns), then confident-learning style cleanup.
Note: my old project's convention was "real-world data only, no synthetic generators". This new project probably needs synthetic corruption on real clean data; that is a deliberate change.

## What I want you to do now
1. Read the carry-over docs and code. Do not copy files into `src/` yet.
2. Ask me what the data is (text, tabular, sensor, files, other), what "corrupted" means, whether I have any clean or labelled data, and what output I need (detect only, locate, or repair).
3. Based on my answers, propose: the TM formulation (classification of corruption type? per-position repair classification? detect-then-repair?), the feature encoder replacing the n-gram `Binarizer`, how to get training labels, and the evaluation plan (grouped splits, CV, multiple seeds, classical baselines, paired tests).
4. Stop and check in with me before implementing. Then move `core/` into the new package, rename "language/snippet" terminology, and keep the old tests passing as the safety net.

## Working preferences
- Explain each step in plain language, as to a second-year CS student.
- Check in at the start (plan + choices) and at the end of each step; no mid-step stops unless something surprising happens.
- Conventional Commits, ruff line length 100. I run git myself: hand me the commit commands and a PR title + description. No `Co-Authored-By` or "Generated with" trailers.
- Keep docs updated after each step (progress log, issues-and-fixes, changelog). Add a `docs/concepts.md` entry for any new idea.
- TMU and plotting libraries are optional extras; core code must import without them.
- Report TM results as means over 5 seeds with spread; choose settings on CV only, never on test.
