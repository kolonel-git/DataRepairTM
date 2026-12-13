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

## Phase 0: Harness (no model)  [status: complete]

- Loader that builds the mixed datasets: corruption rate `p` in {10%, 30%, 50%}, seeds 1-5.
- Metrics: detection P/R/F1, localisation (position-level) F1, repair exact match, damage rate
  (clean rows changed), edit-distance reduction, validator pass rate.
- Per-format `is_valid` check (Python port of the artifact's RE2 patterns). Scoring only, never
  used for training.
- Caveat: some "valid" rows are not semantically valid (`191.903.304.208`, `2051-12-32`), so exact
  match to the original is the main repair metric.
- **Exit:** oracle repair scores 100%; do-nothing scores the corrupted baseline.

## Phase 1: Baselines (they set the bar)  [status: complete; see docs/BASELINES.md]

1. Do-nothing.
2. Position-wise consensus (character class / mode per position), fixed-width formats.
3. Shape template: map strings to a shape like `dddd-dd-dd`, take the majority, repair to it.
4. Nearest likely-clean neighbour by edit distance.
5. Character n-gram language model: flag low-probability positions, substitute the likeliest.
6. Classical masked-position predictor (logistic regression / random forest) trained on the dataset.
7. Reference only: beta-Max (86.9% repaired, 782/900, paper Table 2) and eRepair numbers from the paper. Running beta-Max via
   Docker is optional and later.

**Exit:** results table, baselines x format x corruption level.

## Success criteria: match first, improve later (user decision 2026-12-10)

> **Open conflict (D-046, 2026-12-11).** The owner's goals state that the TM must measurably beat
> counting baselines and that matching is not a success. That contradicts the "match first"
> rule below, which has not been withdrawn. Until the owner decides, every comparison in the
> variant study reports both readings: non-inferiority (margin 0.05) and superiority (95% CI
> excluding 0).

Phases 2-5 aim to **match** the best baseline and to produce **readable rules**. No phase claims
to beat a baseline. Improvement and superiority claims belong to the optimisation stage after
Phase 6, and only after its own approval. "Match" means non-inferior within a stated margin, not
"higher". All numbers are pooled over seeds; tests and confidence intervals are taken over
distinct base strings or mutants, never over seeds (seeds share the same 100 originals).
Prerequisite for every test below: per-row outcomes keyed by original id (the runner saves only
per-run aggregates today; see DECISIONS P-13).

## Phase 2: Signature learner (the on-the-fly part)  [status: closed as a negative result (D-046); see docs/PHASE2_RESULTS.md]

**Outcome (2026-12-11 review).** The promised task ("predict a position's class from the rest of
the row") was not tested: the built encoder (TM_DESIGN, D-040) used only a one-hot of the
position, so the TM is identical to a per-position modal-class counter (13,500 of 13,500 row
flags), theta and denoising rounds are inert, and the class target cannot propose a digit. The
"partly met" gate is passed by the shortcut probes. Phase 2 is superseded by Phase 2b.

- Binary encoding per string: character class and exact character per position, class bigrams,
  length bucket, global flags. Fixed-width formats first (date, time, isbn).
- Self-supervised target: mask a position, predict its character class from the rest of the row.
  One TM per position, or one shared TM with a position feature. Trained on the corrupted dataset.
- Noise handling: out-of-fold confident-learning loop. Fit, down-weight or drop implausible rows,
  refit, 2-3 rounds.
- Dump clauses as readable rules.

**Exit (match, on DB corruption, date / time / isbn, every p; amended 2026-12-10, D-041):**
- Detection F1 >= 0.95. This is a sanity gate only: the `probe_symbol_or_length` and
  `probe_position_support` probes pass it too, so passing it is not evidence of format learning,
  and the results must say so. Report row agreement with both probes on every dataset.
- No damage gate in Phase 2: a detection-only method returns rows unchanged, so damage is 0 by
  construction. Report the clean-row false-alarm rate as a preview of Phase 3 damage.
- Readable rules: the top-k clauses per class (smallest k in {1, 2, 4, 8, 16} that passes) must
  agree with the full TM's row flag on >= 95% of rows AND reproduce >= 95% of its flagged rows.
  Report k, the number of rules and the literals per rule.
- Known expected failure (disclosed in advance): valid isbn rows ending in `X` are flagged, so
  isbn at p = 0.1 is expected to miss the F1 gate. One configuration stays shared across formats;
  no isbn-specific fix in Phase 2. A position-consistency fix may be tested in the optimisation
  stage, declared in advance.
- Report the TM next to `shape_template` and both probes. No "beats" wording.

## Phase 2b: TM variant study  [status: run 2026-12-11; see docs/VARIANT_STUDY.md and docs/VARIANT_RESULTS.md]

Directive: user, 2026-12-11 (D-046). Pre-registered in `docs/VARIANT_STUDY.md` before any
variant was trained (D-047). Branches `variants/*`.

- **Task:** masked exact-character prediction from context (neighbouring characters and
  classes, position from start and end, field coordinates), out-of-fold by row inside each
  dataset; repair by a shared greedy edit search with an abstention margin chosen on the dev
  fold. Only the scorer differs between methods.
- **Variants:** V1 coalesced TM; V2 V1 read through Helin's probability score; V3 convolutional
  coalesced TM over the whole row; V4 Graph TM (GPU, reduced scope, see deviations).
- **Comparators:** position-only modal counter (= the Phase 2 TM), Witten-Bell back-off counter
  and logistic regression on the same features, `shape_template`.
- **Data:** date, time, isbn, url; DB corruption and a new hard mode without injected symbols;
  p = 0.3, seeds 1-3, both folds. ipv4 and ipv6 run once at the end as confirmation.
- **Gates:** G0 context gain of counting; G1 scorer log-loss and top-1 vs the best counting
  comparator; G2 `repair_exact` vs each comparator per level (non-inferiority and
  superiority), damage <= 0.02 with upper bound <= 0.04 pooled per level.
- **Outcome (D-049):** G1 failed for every variant. Best: V1, which beats the position-only and
  Witten-Bell counters but is +0.083 nats behind logistic regression on the same features
  (parity on the confirmation formats). G2 failed for every method, including the
  comparators, under both the registered and the revised repair search. Next steps need an
  owner decision (DECISIONS D-049).

## Phase 2c: Fresh-format scorer test  [status: closed 2026-12-13, Fail (D-052); see docs/FRESH_FORMAT_RESULTS.md]

Directive: user, 2026-12-13 (D-050). One question: does the coalesced TM at 60 epochs beat the
best comparator on masked-character log-loss on two unused formats (json_small, tinyc)? A
context-gain gate runs first; there is no repair stage. "Beat" governs this test only. These two
formats are an exception to "No new data" below. Implementation and the run were approved (D-051).

## Phase 3: Locate and repair  [status: approved (D-053), pre-registered in docs/PHASE3_STUDY.md (D-054)]

- Locate: position is suspect when the TM's predicted class disagrees with the observed one, scored
  by class-sum margin.
- Repair: substitution via predicted class plus a frequency table or n-gram; deletion/insertion via
  alignment to the learned template.
- Detect-then-repair: repair only flagged rows; track damage rate on clean rows.

**Exit (match):** on single, double and triple, `repair_exact` is non-inferior to
`shape_template` with margin 0.05 (one-sided paired bootstrap over distinct mutants, 95%), and the
damage rate is <= 0.02 with its upper 95% bound <= 0.04, pooled over formats and rates per
level (the bound is unattainable per format at n <= 100; docs/SPLIT_DESIGN.md). Report the clean-template ceiling next to
each number. No superiority claim.

## Phase 4: Hard mode and shortcut check

- The DB corruption injects `^ ! & $ %`, which never occur in clean data, and otherwise inserts or
  deletes characters. "Contains one of those symbols, or has a non-modal length" detects every
  corrupted row (`probe_symbol_or_length`; 2-14% of double/triple mutants contain no symbol and
  are caught by length alone). Report the DB as given, and also build harder corruption from the
  same clean rows (digit-for-digit substitution, deletion, insertion, swap, truncation).
- Hard mode uses no symbol alphabet. Report length-preserving and length-changing operations
  separately. isbn digit substitution is a negative control: it cannot be detected from position
  statistics, and no method may be described as detecting it.
- The symbol probes score zero on hard mode by construction, so they are not references there.
  Before setting the target, re-run every baseline and probe on hard mode and take the best
  detector (likely `probe_position_support` or a masked predictor) and the best repairer as the
  references.
- Expect all methods to degrade; say so in the results.

**Exit (match):** on hard mode, detection F1 and `repair_exact` non-inferior to the hard-mode
references with margin 0.05, damage <= 0.02 (upper bound <= 0.04, pooled per level), rules still >= 95% faithful.
Each score is also shown as a fraction of the format's detectability ceiling.

## Phase 5: Variable-length formats

- ipv4, ipv6, url: field-aware features (split on delimiters, per-field length/class, field count).
- pathfile has no mutation DB: needs own corruption. URL has only 71 unique rows.
- The template baselines assume one fixed width, so a variable-length baseline must be built and
  run before "match" means anything here.

**Exit (match):** the Phase 2-4 criteria, applied against the variable-length baseline.

## Phase 6: Experiments and write-up

- Grid: 6 formats x 3 mutation levels x 3 corruption rates x 5 seeds.
- Means with spread; non-inferiority tests vs the best baseline as defined above (paired
  bootstrap over distinct base strings or mutants).
- Hyperparameters (clauses, T, s, epochs, denoising rounds, thresholds) chosen on a held-out split,
  never on the rows being scored: 2-fold swap cross-fitting over originals, frozen hash split
  (approved 2026-12-10; docs/SPLIT_DESIGN.md, DECISIONS D-036).
- Ablations: feature groups, clause count, denoising rounds. Learning curve: rows needed to learn
  the signature. Cost: time, model size, rule readability.
- Optional: beta-Max head-to-head via Docker.

## Optimisation stage (after Phase 6, needs its own approval)

- Only once the match criteria above are met: tune and extend the TM to improve on the baselines.
- Superiority claims go here, with the review's evidence test: on hard mode at p = 0.3, detection
  F1 above the best of {length probe, position-support probe, leave-one-out n-gram} by >= 0.05 on
  date and time, paired bootstrap over base strings, 95% CI excluding 0; repair superiority only
  where the CI excludes 0.

## Order

Phase 0 and 1 on date/time/isbn, then 2 (closed, negative), then 2b (variant study, which
already covers hard mode and url), then 3-6 with the variant the owner selects from 2b, then the
optimisation stage. Each phase starts only after the user approves it; 2b was directed without a
separate gate approval (D-046).

## Assumptions

- Corruption rate is a parameter. The TM never sees which rows are corrupted.
- Rows are independent strings. No cross-row structure.
- From `carryover/`, reuse only the binarizer, TM model wrapper and rule extraction. Ignore the rest.
- TMU pins: Python 3.12, `numpy<2`, `scipy<1.14`, seeds >= 1. Needed from Phase 2 only.
