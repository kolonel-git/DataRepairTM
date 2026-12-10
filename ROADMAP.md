# Roadmap: on-the-fly signature learning and repair with a Tsetlin Machine (TM)

## Framing

- **Input:** one dataset of strings of a single format, partly corrupted. No clean labels.
- **Goal:** learn the format's signature from the data itself, then flag, locate and repair the
  corrupted rows.
- **Why it can work:** most rows are clean, so the majority pattern is the signature. Corrupted rows
  are the outliers.
- **Evaluation data from what exists:** the mutation DBs give `(original, mutated, positions)`.
  For each format, build a mixed dataset of N rows with a fraction `p` corrupted. Each row is the
  DB's `mutated_text` or `original_text`, so ground truth is known for every row.
- **No new data:** all experiments reuse the 100 clean strings per format and the 18 mutation DBs
  in `data/betaMax-paper-Lisensed/`.

## Phase 0: Harness (no model)  [status: in progress]

- Loader that builds the mixed datasets: corruption rate `p` in {10%, 30%, 50%}, seeds 1-5.
- Metrics: detection P/R/F1, localisation (position-level) F1, repair exact match, damage rate
  (clean rows changed), edit-distance reduction, validator pass rate.
- Per-format `is_valid` check (Python port of the artifact's RE2 patterns). Scoring only, never
  used for training.
- Caveat: some "valid" rows are not semantically valid (`191.903.304.208`, `2051-12-32`), so exact
  match to the original is the main repair metric.
- **Exit:** oracle repair scores 100%; do-nothing scores the corrupted baseline.

## Phase 1: Baselines (they set the bar)

1. Do-nothing.
2. Position-wise consensus (character class / mode per position), fixed-width formats.
3. Shape template: map strings to a shape like `dddd-dd-dd`, take the majority, repair to it.
4. Nearest likely-clean neighbour by edit distance.
5. Character n-gram language model: flag low-probability positions, substitute the likeliest.
6. Classical masked-position predictor (logistic regression / random forest) trained on the dataset.
7. Reference only: beta-Max (86.9% repaired, 782/900, paper Table 2) and eRepair numbers from the paper. Running beta-Max via
   Docker is optional and later.

**Exit:** results table, baselines x format x corruption level.

## Phase 2: Signature learner (the on-the-fly part)

- Binary encoding per string: character class and exact character per position, class bigrams,
  length bucket, global flags. Fixed-width formats first (date, time, isbn).
- Self-supervised target: mask a position, predict its character class from the rest of the row.
  One TM per position, or one shared TM with a position feature. Trained on the corrupted dataset.
- Noise handling: out-of-fold confident-learning loop. Fit, down-weight or drop implausible rows,
  refit, 2-3 rounds.
- Dump clauses as readable rules.

**Exit:** detection beats baselines 2-5 at 30% corruption on date, time and isbn.

## Phase 3: Locate and repair

- Locate: position is suspect when the TM's predicted class disagrees with the observed one, scored
  by class-sum margin.
- Repair: substitution via predicted class plus a frequency table or n-gram; deletion/insertion via
  alignment to the learned template.
- Detect-then-repair: repair only flagged rows; track damage rate on clean rows.

**Exit:** repair exact match competitive with the best baseline on single, double and triple.

## Phase 4: Hard mode and shortcut check

- The DB corruption injects `^ ! & $ %`, which never occur in clean data, and otherwise inserts or
  deletes characters. "Contains one of those symbols, or has a non-modal length" detects every
  corrupted row (`probe_symbol_or_length`; 2-14% of double/triple mutants contain no symbol and
  are caught by length alone). Report the DB as given, and also build harder corruption from the
  same clean rows (digit-for-digit substitution, deletion, insertion, swap, truncation).
- Shortcut probe: a model that sees only the 5-symbol flag must be clearly beaten on hard mode.
- Expect all methods to degrade; say so in the results.

## Phase 5: Variable-length formats

- ipv4, ipv6, url: field-aware features (split on delimiters, per-field length/class, field count).
- pathfile has no mutation DB: needs own corruption. URL has only 71 unique rows.

## Phase 6: Experiments and write-up

- Grid: 6 formats x 3 mutation levels x 3 corruption rates x 5 seeds.
- Means with spread, paired tests vs the best baseline.
- Hyperparameters (clauses, T, s, epochs) chosen on a held-out split of the dataset, never on the
  rows being scored.
- Ablations: feature groups, clause count, denoising rounds. Learning curve: rows needed to learn
  the signature. Cost: time, model size, rule readability.
- Optional: beta-Max head-to-head via Docker.

## Order

Phase 0 and 1 on date/time/isbn, then 2 and 3 on the same, then 4, then 5 and 6.

## Assumptions

- Corruption rate is a parameter. The TM never sees which rows are corrupted.
- Rows are independent strings. No cross-row structure.
- From `carryover/`, reuse only the binarizer, TM model wrapper and rule extraction. Ignore the rest.
- TMU pins: Python 3.12, `numpy<2`, `scipy<1.14`, seeds >= 1. Needed from Phase 2 only.
