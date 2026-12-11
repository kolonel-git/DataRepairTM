# TM variant study: pre-registration

Status: **pre-registered 2026-12-11, before any variant was trained.** The commit that adds
this file is the time stamp. Anything changed after a result was seen is listed under
"Deviations" at the end, with the reason. Directive: user, 2026-12-11 (D-046).

## Question

Can a Tsetlin Machine variant learn a format from corrupted rows well enough to beat counting
models on (G1) masked exact-character prediction and (G2) exact repair? Four candidates from the
literature survey (D-047):

| Id | Variant | What is new relative to the Phase 2 TM |
|---|---|---|
| V1 | Coalesced TM (`TMCoalescedClassifier`), focused negative sampling | Shared clause pool, exact-character target, context features |
| V2 | V1 + Helin et al. 2025 probability layer | Same trained V1 models; only the scores change (a layer, not a model) |
| V3 | Convolutional coalesced TM (`patch_dim`) over the whole row | Sees the whole row as a 1-D sequence; clauses slide over windows |
| V4 | Graph TM (`GraphTsetlinMachine`, CUDA, run in WSL) | Row as a chain graph; message passing between characters |

## Data

- **Formats.** Development: date, time, isbn (fixed width), url (variable width).
  Confirmation: ipv4, ipv6, run once at the end with frozen configurations (see below).
- **Corruption modes.**
  - `db`: the artifact DB mutants (existing).
  - `hard`: new generator, frozen in `variants/hardmode.py` and committed before any variant
    result. Per original and level (single = 1, double = 2, triple = 3 operations), operations
    drawn uniformly from: same-class substitution (digit to another digit, lower to lower, upper
    to upper, other characters to another character of the format's clean alphabet), deletion,
    insertion of a character from the format's clean alphabet, swap of two adjacent different
    characters, truncation of the last character. Seeded by
    `sha256("hard-v1|fmt|level|db-index")`. A mutant equal to its original is redrawn. No symbol
    outside the clean alphabet is introduced, so the symbol probe is blind here. isbn digit
    substitution is a negative control.
- **Datasets.** Frozen 2-fold split (`split-v1`, D-036). Fold datasets via the existing
  `make_fold_dataset` logic; hard mode uses the same originals, fold and corruption draw.
  Primary grid: p = 0.3, seeds 1-3, levels single/double/triple, folds A and B, both modes:
  4 formats x 3 levels x 3 seeds x 2 folds x 2 modes = 144 datasets.
  Counting comparators additionally run at p = 0.1 and 0.5 (descriptive only).

## Shared task and features (`variants/features.py`)

- **Masked exact-character prediction.** Every character position of every row is one example.
  The target is the exact character (classes: characters seen in the training rows, plus RARE).
  The model never sees the target character.
- **Context features (binary, one-hot):** character and class at offsets -2, -1, +1, +2 (with
  BOS/EOS); position from start and from end (clamped at 40); field index, offset in field,
  offset to field end, field length (fields split on non-alphanumeric characters, the masked
  position counted as alphanumeric; clamped at 10). Class: digit, lower, upper, other.
- **No self-vouching.** Inside each dataset, rows are split into 5 folds (grouped by row,
  seeded). Every prediction and every repair of a row comes from a model that did not train on
  that row. All rows, corrupted ones included, are training input; the methods never see the
  ground truth.

## Scorers

Every scorer implements `fit(X, y)` and `log_proba(X)` on the same examples.

- **Counting comparators (must be beaten):**
  - `modal`: P(char | position from start), add-alpha smoothing. Equivalent to the Phase 2 TM.
  - `wb_counter`: Witten-Bell interpolated back-off over a fixed ladder of the same features:
    (start, end, l1, r1, l2, r2) -> (start, end, l1, r1) -> (field index, field offset, l1, r1)
    -> (start, l1) -> (start) -> global.
  - `logreg`: multinomial logistic regression on the same binary features.
  - `shape_template` (repair only), unchanged.
- **V1:** `TMCoalescedClassifier`, `focused_negative_sampling=True`, `weighted_clauses=True`,
  on the shared features. Probability: softmax of class sums / (kappa * T).
- **V2:** V1's class sums through Helin's score `p_c = (1 + clip(v_c, -T, T) / T) / 2`,
  normalised over classes, floor 1e-6.
- **V3:** `TMCoalescedClassifier` with `patch_dim = (w, 1)` on the row as a 1-D image of width
  W (format's longest row + 4, right-padded). Channels per cell: character one-hot, class
  one-hot, pad bit, is-target bit. The target cell's character and class channels are zero.
  Probability as V1.
- **V4:** `MultiClassGraphTsetlinMachine`. One graph per example: one node per character,
  properties `C:<char>`, `K:<class>`, `S:<pos from start>`, `E:<pos from end>`, target node has
  `MASK` and no character or class; edges `L` and `R` to neighbours. Probability as V1.

## Grids (capped; TM seed 1 during selection, seeds 2-3 for the selected configuration)

- `wb_counter`: none (parameter-free). `modal`: alpha in {0.1, 1}. `logreg`: C in {0.1, 1, 10}.
- V1: clauses {500, 2000} x `max_included_literals` {2, 4, 8, 32}; T = clauses / 5, s = 5,
  epochs 15.
- V2: none beyond V1 (same models).
- V3: clauses {500, 2000} x window w {3, 5}; `max_included_literals` 16, T = clauses / 5, s = 5,
  epochs 15.
- V4: clauses {500, 2000} x depth {1, 2}; hypervector 1024 bits / 2, message 256 bits / 2,
  T = clauses / 5, s = 5, epochs 15.
- Temperature kappa in {0.05, 0.1, 0.25, 0.5, 1} for every TM (post hoc on stored class sums).
- **Compute rule.** A one-configuration pilot on one fold-A dataset is timed (time only). If a
  variant's projected grid exceeds 8 wall-hours on 20 processes (GPU for V4), its grid is cut to
  the first two clause/second-axis combinations listed. Any cut is reported.

## Selection (cross-fitted, D-036; guard in `selection.py`)

1. **Scorer configuration and kappa:** lowest pooled dev-fold log-loss of masked prediction on
   the clean rows' characters, pooled over formats, modes and levels. One configuration per dev
   fold; fold A's choice is scored on B and vice versa.
2. **Abstention margin delta** (repair, all scorers alike): from {0, 0.5, 1, 2, 4, 8, 16} nats,
   chosen by `selection.select` on the dev fold: maximise pooled `repair_exact`, damage <= 0.01,
   ties to the larger delta.

## Repair (shared, `variants/repair.py`)

- **Row score:** sum over positions of `log p(char | context) - log q(char)`, where q is the
  add-one unigram distribution of the training rows (a null model, so length changes are not
  rewarded or penalised by themselves).
- **Search:** greedy, up to 4 edits. At each step, candidates are single edits at the 3
  lowest-scoring positions and at the row end: substitute with any alphabet character, delete,
  insert any alphabet character before or after. The best-scoring candidate is taken; a step is
  kept only if it raises the row score by more than delta; the search stops at the first step
  that does not.
- **Output:** the edited row (flagged, suspects = edited input positions) or the input row
  unchanged.

## Metrics and gates (both D-033 readings reported; the owner decides which governs)

- **G0 (feasibility):** `wb_counter` vs `modal` dev+test log-loss per format and mode.
  A format whose context gain has a 95% CI including 0 is labelled "counting-sufficient": no TM
  superiority is possible there, and that is said before any TM result is shown.
- **G1 (scorer):** per format and mode, mean per-character log-loss and top-1 on clean rows,
  TM minus best counting comparator, paired bootstrap over originals (within format), 95% CI.
  Superiority if the CI excludes 0 in the TM's favour. Also by character type (digit, letter,
  delimiter).
- **G2 (repair):** per level, pooled over formats and modes, and per mode: `repair_exact` TM
  minus each comparator (`shape_template`, `wb_counter`, `logreg`, `modal` repair).
  Non-inferiority: one-sided lower bound > -0.05. Superiority: lower bound > 0. Damage: <= 0.02
  with upper bound <= 0.04, pooled per level (D-036). Also `row_accuracy`,
  `valid_rate_corrupted`.
- **V2 only:** expected calibration error (15 bins) and Brier score of masked prediction,
  against V1's softmax; damage vs `repair_exact` curve over delta.
- **Cost:** training and scoring wall time, model size (clauses x literals).
- **Variance:** the selected configuration of each TM rerun with TM seeds 2 and 3 on the test
  folds; spread reported.

## Confirmation (ipv4, ipv6)

After all development results are written, the per-fold selected configuration and delta of
every scorer run once on ipv4 and ipv6 (p = 0.3, seeds 1-3, both modes). No change is made
after seeing them. Disclosure: two reviewers looked at a few ipv4/ipv6 rows and the length
distributions on 2026-12-11 (D-048); no method result on them exists.

## Deviations

Each entry was written before the affected result was seen.

1. **Brier score dropped** (before any TM result). The stage-1 records store per-position
   log-loss, top-1 and calibration bins, not full distributions, so the Brier score cannot be
   computed after the fact. Log-loss (a proper scoring rule) and ECE are reported instead.
2. **Fast class sums** (before any TM result). TMU's coalesced `predict` loops over examples in
   Python. V1's class sums are recomputed exactly from the clause pool in vectorised form; a
   test checks equality with `predict`. V3 and V4 use their library's own scoring.
3. **Repair stage compute cut for V3 and V4** (before any TM result; pilots timed only). The
   repair search scores every single-edit candidate of a row, one masked example per position.
   Measured: V3 needs about 95 s per url row (2 rows, 190 s), V4 scores one graph per kernel
   launch. If a variant's projected repair stage exceeds 8 wall-hours, its repair stage runs on
   seed 1 only (48 datasets), and every comparator is compared with it on exactly those
   datasets. The masked-prediction stage keeps the full design (with the grid cut rule above).
5. **V4 scope cut** (before any V4 result; pilot timed only, with the CPU saturated by other
   jobs). The library scores and trains one graph at a time from Python. Measured per fit:
   50-95 s (date), about 160 s (url); one repair step for one url row: 250-420 s. Projected:
   about 74 GPU-hours for the masked-prediction grid, days for repair. Cut, applied before any
   V4 number exists: masked-prediction grid reduced by the grid rule to clauses 500 x depth
   {1, 2}, on seed 1 only (48 datasets), 3 GPU processes; repair on the fixed-width formats only,
   seed 1, the configuration(s) chosen on dev. V4's url repair is not run. Comparisons with V4
   use exactly its datasets.
6. **Graph TM launch grid.** The library's default CUDA grid (832 x 128 threads) exceeds the
   random-number states pycuda allocates on this 24-SM GPU and crashes with an illegal memory
   access; the grid is sized to the allocated states (192 x 128).
7. **Registered repair stage failed; one revision** (2026-12-11, after the counting
   comparators' repair results, before any TM repair result and before any TM masked-prediction
   result was opened). Under the registered search no abstention margin met damage <= 0.01 for
   any comparator: the fallback picked the largest margin (16 nats) on both folds for every
   scorer, and test `repair_exact` was 0.000-0.018 (`shape_template` 0.145). That
   cross-fitted counter table has been seen; it is reported as the registered G2 result
   (`results/variants/g2_counters.jsonl`). Diagnosis on dev fold A only (db, single,
   fixed-width, `logreg` and `wb_counter`): the original is among the first-step candidates for
   72-83% of corrupted rows but ranks median 13-22 (top-1 for 8-14%); on clean rows the best
   edit already gains a median 4.4-8.9 nats, about 40% of it from neighbour positions whose
   context the edit changes. The row-sum objective double-counts and rewards making clean rows
   more typical.
   - **Registered search for TMs:** not run for any TM (shown uninformative for all methods).
   - **Revision (`variants/repair2.py`, records tagged `repair: v2`), applied to every scorer:**
     locate, then repair. One masked pass gives each position's surprisal
     `-log p(char | context)`. The most surprising position is edited first; the candidate
     operations there are substitution by any character, deletion, and insertion of any
     character before it, each scored by one local term only: the masked log-probability at
     that position in the edited row, minus the observed character's term before the edit.
     A step is recorded with its position's surprisal and gain, then the row is rescored; at most
     4 steps. The output for a surprisal threshold tau in {2, 3, 4, 6, 8, 12} and an edit cost
     lambda in {0, 1, 2, 4, 8} follows the path while the step's surprisal > tau and gain >
     lambda. (tau, lambda) is chosen per dev fold by `selection.select` (max `repair_exact`,
     damage <= 0.01, ties to the larger tau then lambda).
   - **Sanity gate, declared now:** on dev fold A (db, single, date/time/isbn, seeds 1-3),
     `logreg` with the revised search, at the (tau, lambda) chosen on fold A, must reach at
     least half of `shape_template`'s `repair_exact` with damage <= 0.01. If it fails, there is
     no further revision: G2 is reported as "repair stage failed for all methods" and G1
     (masked prediction) is the primary TM-versus-counting evidence.
   - Tuning used dev fold A only; the test table of the registered search had been seen.
   - **Gate outcome: FAILED** (dev fold A, db, single, fixed-width, seeds 1-3). At the
     selected (tau 12, lambda 8) `logreg` reached `repair_exact` 0.030 and damage 0.013;
     `shape_template` 0.548 and 0.013. No (tau, lambda) met damage <= 0.01 (best feasible-looking
     trade-off: tau 6, `repair_exact` 0.23 at damage 0.022). The residual 0.013 damage is 4 clean
     rows, all valid isbn rows ending in `X` (verified afterwards, for both `logreg` and
     `shape_template`): `X` is rare or absent in the training rows of a 50-row fold. As declared, there is no further revision.
   - **Consequence:** G2 is reported as "repair stage failed for all methods". G1 (masked
     prediction) is the primary TM-versus-counting evidence. The revised search is still run,
     unchanged, for every scorer (counters, V1, V2, V3, and V4 within its cut), and reported as
     descriptive only: it shows whether a better scorer yields better repair under one fixed
     search, not whether any method repairs well.
8. **V4 repair cut lifted to all formats** (before any V4 result). The revised search needs
   three masked passes per row and step instead of hundreds, so V4's repair stage covers all
   four development formats on its seed-1 datasets (it adds coverage and selects nothing).
9. **Exploratory training-length check (post hoc, after the G1 results were seen; no claim
   rests on it).** The Graph TM reached only 0.33 training top-1 at the registered 15 epochs
   (0.52 at 60 epochs, in-sample, one dataset). To show how much the registered training budget
   limits the TMs, V1's selected configuration is re-run with 60 epochs (`cotm_e60`) on the
   seed-1 datasets and compared with `logreg` on the same datasets. Reported separately and
   labelled exploratory.
10. **V4 confirmation limited to masked prediction** (before any V4 confirmation result). With
    the GPU saturated, V4 confirmation runs at about 3 datasets per 10 minutes; its repair stage
    would add 2-3 hours for a variant whose development `repair_exact` was 0.000. V4's ipv4/ipv6
    repair is not run.
11. **V4 confirmation abandoned** (owner instruction, 2026-12-11: "if it takes too long or
    fails, just report the model as a failure and move ahead"). The WSL virtual machine
    restarted repeatedly during the run; it stopped at 15 of 24 datasets. The partial output is
    not analysed. V4 is recorded as failed.
4. **V4 seeding.** The Graph TM has no seed argument; the hypervector draw is seeded with NumPy,
   the GPU random numbers are not. V4 runs are not bit-reproducible.
