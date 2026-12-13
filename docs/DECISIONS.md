# Decision log

Running record of technical decisions, the code changes they caused, and the reasons. Newest
entries go at the end of each section. Entries are never rewritten; if a decision is reversed, add
a new entry that supersedes it and mark the old one `Superseded by D-xxx`.

## How entries are written

Each entry has: **Decision**, **Why**, **Alternatives rejected**, **Consequences / risks**,
**Code** (files touched), and **Status** (`accepted`, `pending`, `superseded`).
"Evidence" names the test or measurement that supports the reasoning. Where the reasoning is a
belief that has not been tested, the entry says so.

Model attribution follows `docs/MODEL_POLICY.md`. Unless stated, work was done by the default model
(Sonnet 5.5) in the main session.

---

## A. Phase 0: harness (inherited; recorded from code and docstrings)

### D-001 Ground truth comes from the DB `original_text`
- **Decision:** clean rows are the DB originals, never `data/combined/<fmt>.txt`.
- **Why:** `combined/url.txt` keeps spaces that the DB originals encode as `%20`, so 9 of its 100
  rows fail validation. Evidence: `test_combined_url_file_has_invalid_rows`.
- **Code:** `data.py::make_dataset`. **Status:** accepted (also a CLAUDE.md convention).

### D-002 Dataset construction
- **Decision:** a seeded `random.Random(seed)` picks `round(rate * 100)` rows to take their
  mutated text. Seeds start at 1; seed 0 is rejected.
- **Why:** deterministic and exact corruption rate. Seed convention is forced by TMU later
  (CLAUDE.md).
- **Consequence:** seeds change only which rows are corrupted. The 100 base strings are fixed, so
  seed spread understates real variance (also recorded in `BASELINES.md`).
- **Code:** `data.py`. **Status:** accepted.

### D-003 Strip only the trailing newline from DB text
- **Why:** a mutation can replace the newline with a symbol, which then appears as an appended
  character that must be kept (`data.py::load_mutations` docstring).
- **Status:** accepted.

### D-004 Validators are Python ports of the artifact's RE2 patterns, scoring only
- **Why:** used for `valid_rate`, never for training, so no ground-truth leakage into methods.
- **Risk:** some "valid" strings are semantically wrong (`2051-12-32`), so exact match to the
  original is the main repair metric.
- **Code:** `formats.py`. **Status:** accepted.

### D-005 Metric defaults and edit-position convention
- **Decision:** if a method gives no `flagged`/`suspects`, flagged means "output differs from
  input" and suspects are the changed positions. Edit positions use `difflib` alignment; a
  deletion is marked at the character now in that place, clamped to the last index.
- **Why:** gives every method a score without extra interface. The convention is stated as
  well-defined, not unique truth (`metrics.py` docstring).
- **Risk:** a method that rewrites a whole row gets inflated localisation false positives.
- **Code:** `metrics.py`. **Status:** accepted.

---

## B. Phase 1: runner and baselines (2026-12-06 session)

### D-006 Methods receive only the input rows
- **Decision:** a method is `rows -> Repair`. It never gets `Dataset`, `clean` or the corruption
  mask.
- **Why:** evaluation integrity. Passing the dataset object would let any method read ground
  truth by accident. The interface makes leakage impossible rather than relying on discipline.
- **Alternatives rejected:** passing `Dataset` (leak risk); passing rows plus the validator
  (would let methods use the validator for training, which Phase 0 forbids).
- **Evidence:** `test_methods_see_only_rows_and_are_scored_on_shared_data`.
- **Code:** `api.py`, `runner.py`. **Status:** accepted.

### D-007 One dataset per cell, shared by all methods
- **Why:** methods are compared on identical inputs, so a difference cannot come from a different
  corruption draw. Also avoids rebuilding each dataset per method.
- **Code:** `runner.py::run_grid`. **Status:** accepted.

### D-008 Summaries are mean and sample standard deviation over seeds; NaN skipped
- **Why:** roadmap Phase 6 asks for means with spread. NaN arises only when a metric is undefined
  (for example `repair_exact` with no corrupted rows), and averaging NaN would hide the other seeds.
- **Risk:** with 5 seeds the standard deviation is itself noisy.
- **Code:** `runner.py::summarise`. **Status:** accepted.

### D-009 No oracle method inside the runner
- **Why:** an oracle needs ground truth, which D-006 hides from methods. The oracle is still
  checked in `test_oracle_scores_perfect`, where the test builds it from `ds.clean` directly.
- **Status:** accepted.

### D-010 `.gitignore` and untracking bytecode
- **Decision:** ignore `__pycache__`, `*.pyc`, tool caches, virtualenvs, build output and
  `results/`. The tracked `.pyc` files from the initial commit are removed from the index by the
  user (`git rm -r --cached`).
- **Why:** bytecode in git is noise and differs by Python version (the tracked files were
  `cpython-314`, while CLAUDE.md pins 3.12). `results/` is regenerable, so it is not committed.
- **Note:** only the user runs git (CLAUDE.md). **Status:** accepted.

### D-011 `Repair`/`Method` moved to `api.py`
- **Why:** `baselines.py` needs `Repair`, and `runner.py` needs to import the baselines. With
  `Repair` in `runner.py` that was a circular import. A tiny shared module is the least invasive
  fix.
- **Alternatives rejected:** lazy imports inside functions (hides the dependency).
- **Code:** `api.py` (new), `runner.py`, `baselines.py`. **Status:** accepted.

### D-012 Baseline scope: fixed-width formats only, two stages
- **Decision:** baselines 2-5 and 6 target `date`, `time`, `isbn`. Variable-length formats wait
  for Phase 5.
- **Why:** roadmap order says Phase 0-1 on date/time/isbn. Template methods assume one modal
  width, which is false for ipv4/ipv6/url.
- **Status:** accepted.

### D-013 Template acceptance threshold fixed at 5% per position
- **Decision:** a character class (digit, or the exact non-digit character) is accepted at a
  position if at least 5% of modal-length rows carry it there.
- **Why:** the ISBN check digit `X` appears in 9% of clean rows, so an exact-consensus rule would
  mark valid ISBNs as corrupt and cause damage. Injected symbols land on a given position in only
  a few rows at most. 5% separates the two in the data.
- **Evidence:** `test_isbn_check_digit_x_is_accepted`; zero damage on date/time/isbn single; at
  p = 0.5 triple a symbol class was accepted at one position in 1 of 5 seeds
  (checked 2026-12-06).
- **Risk:** the threshold is a prior chosen after looking at the `X` rate, not tuned on scored
  rows. It is dataset-informed, so Phase 6 should state it as such. Brittle if a legitimate
  character class falls below 5%.
- **Review update (2026-12-07):** the leak mechanism is different from the one tested above. At
  triple, p = 0.5 the template accepts the digit class at delimiter slots in most seeds (shifted
  same-length mutants exceed 5% support), which lowers repair. Disclosure needed: the threshold
  is a researcher prior informed by the clean `X` rate.
- **Status:** accepted; revisit when ipv4/ipv6/url are added.

### D-014 Template learned from rows of the modal length only
- **Why:** position statistics are meaningless across rows of different length, and modal-length
  rows are the bulk. **Risk:** rows shifted by a deletion plus an insertion still pollute counts
  slightly. **Status:** accepted.

### D-015 Two template baselines that differ only in repair
- **Decision:** `position_consensus` repairs by position-wise substitution plus truncate/pad.
  `shape_template` uses the same template and detection but repairs by minimum-cost alignment.
- **Why:** isolates the value of alignment. Both are listed in the roadmap; making them differ in
  exactly one component makes the comparison interpretable.
- **Evidence:** identical on single corruption, diverging on triple (observation 3 in
  `BASELINES.md`).
- **Alignment details:** unit cost for substitution, insertion and deletion. Tie-break prefers a
  diagonal move, then extra row character, then missing character. The tie-break is arbitrary
  and untested for effect. **Status:** accepted.

### D-016 `nearest_neighbour`: replace only non-conforming rows, ties to the smallest string
- **Why:** replacing conforming rows would damage clean data and hide the detection effect. The
  lexicographic tie-break makes output deterministic. The method is kept even though it is weak,
  because the roadmap lists it and its failure (valid but wrong) is informative (observation 4).
- **Status:** accepted.

### D-017 `ngram_lm` design and parameters
- **Decision:** character trigram, add-k with k = 0.1, flag a character at probability below 0.02,
  substitute the likeliest character given the repaired prefix, truncate if end-of-string is
  likeliest. Trained on the corrupted rows themselves.
- **Why:** roadmap item 5. Training on the corrupted data matches the setting (no clean labels).
  Truncation handles the common appended-symbol corruption without an alignment step.
- **Risk:** the values (order 3, k, 0.02) are untuned defaults. Result: weak detection. Reported
  as is.
- **Status:** accepted.

### D-018 No tuning of baseline parameters on scored data
- **Decision:** all baseline parameters are fixed a priori. Poor results (n-gram recall, masked
  predictor damage) are reported, not tuned away.
- **Why:** evaluation integrity (MODEL_POLICY: never tune on the rows being scored). A tuned
  baseline would also need a held-out split we have not defined yet.
- **Consequence:** the baselines may be weaker than their best version. The bar for Phase 2 is
  therefore the best baseline as built, and the write-up must say the baselines were untuned.
- **Status:** accepted; tuning becomes allowed only with a held-out split (Phase 6).

### D-019 Masked-position predictor design (baseline 6)
- **Decision:** one classifier per position, predicting the observed character from one-hot
  characters at the other positions. Predictions are out-of-fold (5 folds, seed 1). A character is
  suspect when its predicted probability is below 0.02, and is replaced by the most probable one.
  Two variants: logistic regression and a 50-tree random forest.
- **Why:** the roadmap lists "logistic regression / random forest"; two models show the result is
  not specific to one. **Out-of-fold is essential:** in-sample, a random forest memorises the
  corrupted character and never flags it.
- **Alternatives rejected:** predicting the character class instead of the character (cannot
  produce a repaired string); a single shared model with a position feature (a Phase 2 TM design
  question, not a baseline one).
- **Evidence:** `test_masked_predictions_are_out_of_fold`. A diagnostic on date/single/p = 0.3/
  seed 1 showed false positives only on digit positions.
- **Result and risk:** damage 35-75% of clean rows. Accepted as a finding, not fixed (D-018).
- **Code:** `baselines.py`, `pyproject.toml` (optional `baselines` extra). **Status:** accepted.

### D-020 scikit-learn is an optional dependency
- **Why:** the harness has no runtime dependencies, and Phase 2's TMU needs `numpy<2` and Python
  3.12, which may conflict with the scikit-learn/numpy 2.x installed here. Tests use
  `importorskip`. **Status:** accepted; a separate environment for Phase 2 is pending (P-3).

### D-021 Model routing used in this session
- **Decision:** the code, tests and docs were written in the main (Sonnet) session. One Haiku
  subagent extracted the beta-Max paper numbers.
- **Why:** MODEL_POLICY lists implementation as Sonnet and "reading result files and extracting
  figures" as Haiku. Design here was small and the choices were reversible, so Opus was not
  escalated to. Test runs and the grid were run inline: they were short, and the policy notes that
  a cold-start subagent costs more than it saves for tiny tasks.
- **Verification:** the Haiku report was treated as a claim. I confirmed the 86.9% (782/900) and
  542 figures and the absence of "83%" as a headline against the extracted paper text. The other
  tables in that report were not independently re-read.
- **Status:** accepted. In hindsight the two interpretive documents (`BASELINES.md` sections 4-5)
  were written by Sonnet and should get the Opus review the policy requires (P-1).

### D-022 Roadmap reference figure corrected: 83% to 86.9%
- **Why:** the paper's Table 2 total is 782/900 = 86.9%. The 83% in the roadmap was not found in the
  paper's headline. **Code:** `ROADMAP.md`. **Status:** accepted.

### D-023 Baseline 7 is reference numbers only
- **Decision:** paper figures are recorded in `BASELINES.md` and never mixed into our results
  table. Running beta-Max in Docker stays optional.
- **Why:** the paper's "repaired" means validator acceptance on a different split and repaired
  records only, while our headline metric is exact match. Placing them side by side would be
  misleading. **Status:** accepted; adding a labelled reference table is pending the user's call.

### D-024 Test choices that encode expectations
- `nearest_neighbour` is excluded from the "reduces edit distance" test, because the method is
  expected to increase edit distance on single corruption; the exclusion is commented in the test.
- Template tests assert zero damage and full recall on the single level only, because that is
  where the shortcut makes the claim valid. They do not assert quality on triple.
- **Status:** accepted.

### D-025 Commit message convention
- **Decision:** objective, academic wording; no co-author trailers; no mention of tooling.
- **Why:** user instruction, 2026-12-06. Overrides the default attribution reminder. Only the user
  runs git; commit text is supplied for them to run. **Status:** accepted.

### D-026 Opus review of baseline interpretation (resolves P-1 in part)
- **Decision:** the interpretation sections of `BASELINES.md` were reviewed by an Opus subagent
  (pivotal-work routing, MODEL_POLICY) with a read-only brief. Its report was treated as a claim:
  the implementing session re-checked the items it could cheaply (symbol-or-length rule, symbol-free
  mutants, non-consecutive mutations, embedded newlines, digit leak into delimiter slots; all
  confirmed) and marked the rest as reported in `BASELINES.md` section 4a.
- **Why:** MODEL_POLICY requires Opus review before claims reach a write-up, and the review found
  wrong explanations in observations 2, 5, 6, 7 and 8 and a wrong description of the corruption.
- **Consequences:** `ngram_lm` is trained on the rows it scores, unlike the masked predictors, so
  it is not a fair bar until it is made out-of-fold. Obs 5 and 6 explanations are disputed, pending
  re-check. The Phase 2 exit criterion is confirmed unattainable as written.
- **Not yet done (needs user decision, see P-2, P-9 to P-12):** code changes to `ngram_lm`, new
  metrics and probes, a base-string-level held-out split, and the ROADMAP edits.
- **Status:** accepted; review text in `BASELINES.md` 4a.

### D-027 `ngram_lm` scored leave-one-out (supersedes the scoring part of D-017; resolves P-9)
- **Decision:** each row is scored and repaired with its own n-grams removed from the counts.
  The old in-sample version is kept as `ngram_lm_insample`, a labelled variant, not a baseline.
- **Why:** in-sample, a row's own corrupted trigram raises its own probability above the
  threshold in sparse contexts, so the model vouches for its own errors. The masked predictors
  are out-of-fold, so the two baselines were not comparable.
- **Evidence:** `test_ngram_is_leave_one_out` (a symbol missed in-sample is flagged LOO). Grid at
  p = 0.3: recall 0.06-0.39 to 0.85-1.00, detection F1 0.11-0.53 to 0.46-0.72.
- **Consequences:** damage rises from 0.00-0.04 to 0.21-0.99 (isbn about 0.98), because rare valid
  trigrams are no longer protected by their own counts. The baseline is honest but harmful.
  Recorded in `BASELINES.md` 4b. Old numbers stay in the 2026-12-06 text of section 4.
- **Code:** `baselines.py`, `runner.py` (variant registry), `tests/test_baselines.py`.
- **Status:** accepted.

### D-028 Detection-only probes in a separate registry (resolves P-10 in part)
- **Decision:** `probes.py` adds `probe_symbol`, `probe_length`, `probe_symbol_or_length` and
  `probe_position_support`. They return rows unchanged and supply only `flagged`. They live in
  `PROBES`, outside `METHODS`, with a `probe_` prefix, and are run only when named.
- **Why:** they quantify how much of a detection score a trivial rule explains. Keeping them out
  of the baseline registry stops any table from presenting them as baselines. The symbol probes
  use knowledge of the corruption generator, which their docstrings state.
- **`probe_position_support` definition (fixed before running):** among modal-width rows, the
  leave-one-out support of character c at position i is the fraction of the other rows with c
  at i. A row is flagged if any character has support below 0.02, or if its width is not modal.
  0.02 was chosen as the project's common threshold, not from data.
- **Evidence:** `tests/test_probes.py`; symbol-or-length equals template flags. Position support
  reaches detection F1 0.92-1.00 without generator knowledge.
- **Status:** accepted.

### D-029 Two metrics added, defaults unchanged (resolves P-10 in part)
- **Decision:** `evaluate` adds `valid_rate_corrupted` (validator acceptance over corrupted rows)
  and `row_accuracy` (fraction of all rows equal to the original). No existing key or default
  changed, so earlier numbers stay valid.
- **Why:** `valid_rate` mixes in clean rows (do nothing = 0.70) and is not comparable to the
  paper. `row_accuracy` is a single net score that rewards repair and penalises damage.
- **Evidence:** `test_new_metrics`. Result: only the template methods beat doing nothing on
  row accuracy; n-gram and masked predictors fall below the floor.
- **Status:** accepted.

### D-030 Threshold sensitivity for masked predictors, without tuning (resolves P-10 in part)
- **Decision:** `masked_lr` / `masked_rf` accept a `tau` argument (default unchanged at 0.02).
  `scripts/tau_sweep.py` reports damage and exact repair at 0.005, 0.01, 0.02 and 0.05.
- **Why:** the review attributed the damage to calibration, not to small folds. A sweep tests
  that. The threshold is not changed, because choosing it from scored rows is tuning, and the
  shared base strings leak across seeds, levels and rates (P-6).
- **Evidence:** RF damage identical from 0.005 to 0.02 (exact-zero probabilities); LR damage
  0.00-0.03 at 0.005 with exact repair 0.34-0.45 on single, still below `shape_template`.
- **Status:** accepted; a tuned variant waits for P-6.

### D-031 Roadmap Phase 4 shortcut sentence corrected
- **Decision:** "contains one of those detects everything" now reads symbol OR non-modal length,
  citing the probe. Factual correction only. The Phase 6 held-out wording and the exit criteria
  were left unchanged, because they change protocol and wait for approval (P-6, P-11).
- **Code:** `ROADMAP.md`. **Status:** accepted.

### D-032 Commits are now made in-session (supersedes the git notes in D-010 and D-025)
- **Decision:** from 2026-12-10 the implementing session runs `git commit` itself, on the user's
  instruction. Commit text stays objective and academic, with no co-author trailers and no
  mention of tooling. Each commit stages explicit paths, runs the tests first and holds one
  logical change. `results/` is never committed. Pushing still requires the user's approval.
- **Note:** `CLAUDE.md` still says "User runs git". It has not been edited: it is the project's
  instruction file, and the user decides that change.
- **Status:** accepted.

### D-033 Success criteria: match first, improve later (closes P-2, P-11, P-12)
- **Decision (user, 2026-12-10):** "For the phase 2 part, you can change the success criteria and
  also change it for the rest of the phases. Don't say you want to beat the baselines yet. Firstly,
  let's try to match it and also get the readable rules in place. Once we've done that, then we can
  move on to try and optimize it." Phases 2-5 now have match criteria (non-inferiority, margin
  0.05; damage at most 0.02; rules reproduce at least 95% of flags). All "beat" and superiority
  wording moved to a new optimisation stage after Phase 6.
- **Why:** the review showed the old Phase 2 criterion was unattainable (baselines at F1 1.00)
  and that the data has little cross-position structure, so "beat" is not a realistic first target.
- **Details recorded in ROADMAP:** Phase 2 gate states that both probes also pass it; Phase 4 drops
  the symbol probe as a reference (it scores zero on symbol-free data by construction) and requires
  re-running baselines and probes on hard mode before the target is set; Phase 5 requires a
  variable-length baseline first; tests are over distinct base strings or mutants, never seeds.
- **Code:** `ROADMAP.md`, `docs/BASELINES.md` section 5. **Status:** accepted.

### D-034 Python 3.12 environment for the Tsetlin Machine (closes P-3; updates D-020)
- **Decision (approved by the user 2026-12-10):** project virtual environment `.venv` (gitignored),
  created with `uv venv --python 3.12`: Python 3.12.12, tmu 0.8.3, numpy 1.26.4, scipy 1.13.1,
  scikit-learn 1.10.0. A `tm` extra in `pyproject.toml`; exact versions in
  `env/requirements-tm.lock.txt`. From now on tests run with `.venv/Scripts/python.exe -m pytest`.
- **Why:** TMU 0.8.x breaks on NumPy 2 (carryover install notes). One interpreter for all later
  work avoids results that depend on which environment ran them.
- **Evidence:** TMU smoke test (XOR, seed 1, uint32 input) reaches accuracy 1.00. All 94 tests
  pass. The masked, n-gram and template baselines reproduce 36 of 36 checked metrics exactly
  against the numbers produced under Python 3.14 / numpy 2.5 / scikit-learn 1.9, so the
  documented results stand.
- **Status:** accepted.

### D-035 Held-out split design received (P-6 design step; proposal only)
- **What happened:** the split design was sent to the strong-tier reviewer (pivotal experiment
  design, MODEL_POLICY), read-only, as approved by the user on 2026-12-10. Its recommendation is
  recorded in `docs/SPLIT_DESIGN.md`: 2-fold swap cross-fitting over originals, a frozen hash-based
  split, configurations chosen on one fold and scored on the other, paired comparisons against
  baselines re-run on the same folds, and statistics clustered by original.
- **Verification by the implementing session:** index alignment across levels (date, time, isbn
  aligned; ipv4, ipv6, url not), url's 70 unique originals, and the Clopper-Pearson bounds were
  re-computed and match. The claim that corrupted sets are nested across rates holds in 4 of 5
  seeds (seed 5 has one exception); the conclusion is unaffected. Power figures and the damage
  proxy were not re-computed.
- **Consequence for the approved criteria:** the damage bound (upper 95% bound <= 0.04) is only
  attainable when pooled over formats per level. Changing the ROADMAP pooling unit needs the user.
- **Status:** superseded by D-036 (approved).

### D-036 Held-out split adopted; damage bound pooled per level (closes P-6 design)
- **Decision (user, 2026-12-10, "Yes, move ahead"):** adopt `docs/SPLIT_DESIGN.md` as the tuning
  protocol, and state the damage criterion (<= 0.02, upper 95% bound <= 0.04) as pooled over
  formats and rates per level.
- **Why:** seeds, levels and rates share the same 100 originals, so only an original-level split
  avoids tuning on scored rows; cross-fitting keeps every original in a test fold once. The bound
  cannot be met per format (0 damaged of 50 already gives an upper bound of 0.058).
- **Alternatives rejected:** single 50/50 split (halves test power); fit on all rows and select on
  dev rows (test rows enter tuning fits); separate dev format (loses a format).
- **Code:** `ROADMAP.md` (Phase 3, 4 exits, Phase 6), `docs/SPLIT_DESIGN.md`. Implementation
  follows (splits, fold datasets, per-row outcomes P-13, selection guard, statistics).
- **Status:** accepted.

### D-037 Phase 2 started; TM formulation sent to the strong tier (P-5)
- **Decision (user, 2026-12-10):** Phase 2 approved. The TM formulation (P-5) goes to the
  strong-tier model as a read-only design task, per MODEL_POLICY (TM design is Opus work). The
  split and per-row infrastructure is built first, since no Phase 2 exit can be tested without it.
- **Status:** accepted; design pending.

### D-038 Commit and push responsibility
- **Decision (user, 2026-12-10):** the implementing session makes commits in academic wording with
  no mention of the assistant and no co-author lines, and asks before pushing. `CLAUDE.md` updated
  from "User runs git" accordingly.
- **Status:** accepted.

### D-039 Split, per-row outcomes, selection and statistics implemented (closes P-6, P-13)
- **Decision:** implement `docs/SPLIT_DESIGN.md` as approved (D-036).
  - `splits.py`: hash-ordered greedy assignment keyed by original text, committed in
    `splits/split_v1.json` and re-verified on every load; `make_fold_dataset` builds a dataset
    from one fold (canonical hash order, `round(p * n_fold)` mutants drawn with
    `random.Random(seed)`). `make_dataset` is unchanged; `Dataset` gains optional `ids` and `fold`.
  - `metrics.row_outcomes` / `pooled_scores`: per-row records keyed by original, micro-averaged
    scores over any pooling.
  - `selection.py`: the pre-registered rule (max pooled dev `repair_exact` subject to pooled dev
    damage <= 0.01, ties to the smaller model) and a guard that raises on any record whose
    original is not in the dev fold.
  - `stats.py`: paired one-sided cluster bootstrap (originals resampled within format, seed 1)
    for non-inferiority, damage with a cluster-bootstrap and a conservative Clopper-Pearson upper
    bound (an original counts as damaged if any clean appearance was changed).
  - `runner.py --folds A B`: fold protocol, writes `rows.csv` next to `runs.csv`.
- **Why:** needed before any Phase 2/3 exit can be tested (P-13).
- **Evidence:** 120 tests pass, including: committed split equals computation; balance 50/50
  (url 54/46); originals identical across levels for all six formats; per-row aggregation equals
  `evaluate`; guard rejects test-fold and relabelled records; Clopper-Pearson reproduces the five
  bounds in the design doc. End-to-end: the fold protocol yields 288 distinct mutants per level
  (design: 288); `shape_template` pooled per level has damage 0.003-0.007 with Clopper-Pearson
  upper bound 0.021, so the reference itself passes the damage rule.
- **Not verified:** bootstrap coverage with few damaged originals (not simulated).
- **Status:** accepted.

### D-040 Phase 2 TM design received (P-5; proposal only)
- **What happened:** the TM formulation was designed by the strong-tier model (MODEL_POLICY: TM
  design is Opus work), read-only, with prototype runs in a scratch directory. Recorded in
  `docs/TM_DESIGN.md`: one shared multi-class TM over character class with a position feature and
  an END target, out-of-fold denoising rounds with a 50% drop cap, rules faithfulness as row
  agreement of the top-k clause set, 48-configuration grid.
- **Verification by the implementing session:** 9 isbn originals end in `X` (2 in fold A, 7 in
  fold B); a detection-only method gets damage 0 by construction in `evaluate`. Prototype metrics
  were not re-run.
- **Integrity note:** the prototype looked at outcomes on scratch-split data before selection.
  All date, time and isbn data was already examined in Phase 1 (SPLIT_DESIGN disclosures); this
  adds the `X` false-flag finding as a known prior, disclosed in the write-up.
- **Status:** superseded by D-041 (approved).

### D-041 Phase 2 design approved with three amendments to the exit
- **Decision (user, 2026-12-10, "approve all three as recommended"):**
  1. isbn: accept the expected failure at p = 0.1 (valid `X` check digits flagged) and disclose it;
     keep one shared configuration; a position-consistency fix may only be tested later, declared
     in advance (designing it now would be tuning to an observed failure).
  2. Faithfulness: the top-k clause set must reach row agreement >= 0.95 AND reproduction >= 0.95.
     Agreement alone was the reviewer's proposal; reproduction was added by the implementing
     session because agreement is dominated by clean rows (5 flagged of 50, 3 caught: agreement
     0.96, reproduction 0.60).
  3. Phase 2 damage gate removed (vacuous for detection only); clean-row false-alarm rate
     reported instead. Not a gate, since detection F1 already penalises false alarms.
- **Also approved:** implementation of TM_DESIGN steps 1-4 (encoder, model wrapper, detector, rule
  extraction); the full 48-configuration grid needs separate approval.
- **Code:** `ROADMAP.md` Phase 2 exit, `docs/TM_DESIGN.md`. **Status:** accepted.

### D-042 TM detector implemented (TM_DESIGN steps 1-4)
- **Decision:** package `src/datarepair/tm/`: `encode.py` (position one-hot, END target, rare
  classes to `?`), `model.py` (TMU wrapper, clause table), `detect.py` (out-of-fold rounds, drop
  cap, final model, `Repair` with flags and suspects), `rules.py` (top-k clause sets,
  faithfulness with both thresholds, text rendering).
- **Implementation choices not fixed by the design:**
  - Class count fixed by subclassing TMU's `TMClassifier.init_num_classes` (TMU uses max(y) + 1,
    so a fold missing the highest class would build a smaller model).
  - Own clause table instead of the carryover `TMState`: the design needs only include masks,
    weights and class sums; recomputed sums equal TMU's exactly (tested).
  - When the drop cap binds, the flagged rows with the smallest maximum margin are kept.
  - The END position maps to the last character for position suspects (same convention as
    `metrics.edit_positions` for deletions).
  - Seeds per fit: `seed + 100 * round + fold`; final model `seed + 999`; all >= 1.
  - TMU-internal NumPy deprecation warnings filtered in pytest.
- **Evidence:** 134 tests pass (14 new: encoder, fixed classes, cap, argmax rule, unchanged rows
  and damage 0, determinism, exact clause sums, nested top-k, rendering). One smoke run (date,
  double, p = 0.3, fold A, default configuration): detection F1 1.00, flags identical to
  `probe_symbol_or_length`, out-of-fold and final flags identical, faithful at k = 8 (72 rules,
  6.6 literals mean), about 7 s. No other dataset was run.
- **Observed, not yet addressed:** the top-weighted clauses are mostly negative votes for symbol
  classes (e.g. "-6 for class '!' if pos not in {1}"), which are valid but not a readable account
  of the format. Rendering may need grouping per class; to be decided with the report format.
- **Status:** accepted. Runner integration and the 48-configuration grid await approval.

### D-043 Phase 2 selection rule and grid run (pre-registered before any grid result)
- **Decision:** the pre-registered rule (SPLIT_DESIGN step 4) maximises `repair_exact` subject to
  damage <= 0.01. A detection-only method has constant `repair_exact` (0) and damage (0), so the
  rule would reduce to "smallest model". For Phase 2 the analogue is used: maximise pooled dev
  detection F1 (micro, over formats, levels, rates and seeds) subject to pooled dev clean-row
  false-alarm rate <= 0.01; ties to fewer clauses, then configuration name; if none is feasible,
  lowest false-alarm rate. Fixed in `selection.select(objective=, constraint=)` before the grid
  ran; the Phase 3 rule is unchanged.
- **Grid (approved by the user 2026-12-10):** 48 configurations (TM_DESIGN section 5) x 2 folds x 27
  cells x 5 seeds = 12,960 tasks, `scripts/tm_grid.py`, 20 worker processes, output
  `results/tm_grid/tasks.jsonl` (gitignored). Measured throughput about 33 tasks per minute, so
  about 6.5 hours (the 2-4 hour estimate assumed the single-process speed).
- **Runner:** `tm_detect` (default configuration, not selected) is registered when the `tm` extra
  is installed.
- **Status:** accepted.

### D-044 Phase 2 analysis fixed before results; reference behaviour on fold datasets
- **Decision:** `scripts/tm_report.py` written and tested on synthetic data before any grid result
  was read. Gate unit: per (format, level, rate) cell, detection F1 pooled (micro) over both
  cross-fitted test folds and five seeds, >= 0.95; per-dataset minimum also reported. References
  run on the same fold datasets: `shape_template` and both probes.
- **Observation (reference methods only, single level, p = 0.1, seeds 1-2):** on 50-row fold
  datasets `shape_template` flags valid isbn rows ending in `X` (4 false alarms; none on the
  100-row datasets), and `probe_position_support` raises more false alarms (19 against 4 on
  100-row data). Both are small-sample effects. Consequence: the expected isbn failure at p = 0.1
  is shared by the primary reference, which the report must state.
- **Status:** accepted.

### D-045 Phase 2 grid results recorded
- **What happened:** the approved grid ran to completion (12,960 tasks, 270 minutes). Results in
  `docs/PHASE2_RESULTS.md`.
- **Verified:** gate met in 21 of 27 cells (all date and time; isbn only at p = 0.5); every isbn
  false alarm (303) is a valid `X` row and isbn recall is 1.000; date and time flags identical to
  `probe_symbol_or_length`; 269 of 270 rule sets pass both faithfulness thresholds; out-of-fold
  and final flags agree on every row; 42 of 48 configurations give identical flags everywhere; no
  configuration met the dev false-alarm limit, so the pre-registered fallback chose
  `c40_T20_s3_th-0.25_r2` on both folds.
- **Not yet decided (user):** whether Phase 2 closes with the isbn failure disclosed, and how the
  `X` false alarms are handled before Phase 3 (they would cost about 3% pooled damage).
- **Status:** recorded; Phase 2 exit decision pending.

### D-046 Alignment review and variant-study directive (user, 2026-12-11)
- **What happened:** two independent Opus reviews (one blind, one given the earlier Phase 2
  findings) judged the project against the owner's goals: the TM must learn the format from
  the corrupted data and measurably beat counting baselines on exact repair, on all six formats
  and on hard corruption. Both found the Phase 2 TM identical to a per-position modal-class
  counter (13,500 of 13,500 row flags), with theta and denoising rounds inert, a class target
  that cannot propose a digit, and no evidence on ipv4, ipv6, url or hard mode.
- **Decision (user):** "Create branches and try out the top 4 choices - update the roadmap and
  all other documentation accordingly. Also, do not wait for my approval. Just run everything,
  evaluate it, and create a report." The four are V1-V4 of `docs/VARIANT_STUDY.md`.
- **Open:** D-033 ("match first") against the goals' "matching is not a success" is not
  settled by this directive. The study reports both non-inferiority and superiority for every
  comparison; the owner decides which governs.
- **Status:** accepted.

### D-047 Variant study design (pre-registered)
- **Decision:** masked exact-character prediction with context features, row-grouped
  out-of-fold scoring inside each dataset, a shared greedy repair search with abstention, and
  feature-matched counting comparators (`modal`, `wb_counter`, `logreg`) plus `shape_template`.
  Grids, selection, gates and the hard-mode generator are fixed in `docs/VARIANT_STUDY.md`
  before any variant is trained.
- **Why:** the reviews showed a TM can only beat counting if it can express something a
  feature-matched counter cannot (shared clauses, negated literals, whole-row patterns). The
  comparison must hold features, folds, search and abstention fixed so only the scorer differs.
- **Alternatives rejected:** re-running the Phase 2 grid (its question is answered); a
  detection-only study (the goals rank exact repair first); Regression, sparse, absorbing and
  probabilistic TMs (survey: poor fit or no implementation).
- **Evidence:** literature survey 2026-12-11 (Opus); tmu 0.8.3 API checked in the installed
  package.
- **Status:** accepted.

### D-048 Disclosure: confirmatory formats seen by reviewers
- **What happened:** on 2026-12-11 both reviewers printed the length distribution and a few
  originals and mutants of ipv4 and ipv6 (reserved as unexamined in SPLIT_DESIGN step 9) while
  profiling the data. No method was run on them.
- **Consequence:** ipv4/ipv6 remain the confirmatory formats; the write-up states this exposure.
- **Status:** recorded.

### D-049 Variant study results recorded
- **What happened:** the four variants of `docs/VARIANT_STUDY.md` were run (V4 at reduced
  scope); results in `docs/VARIANT_RESULTS.md`. Deviations 1-9 are logged in the study file,
  each before the result it affects (9 is post hoc and exploratory).
- **Verified:** V1 (coalesced TM) beats the counters the goals name (position-only counter,
  mainly on url; Witten-Bell back-off counter, everywhere) but loses to logistic regression on
  the same features, the registered comparator, so the G1 gate fails; V1 ties logistic
  regression on the confirmation formats (better on ipv6, worse on ipv4). V2 and V3 are not
  competitive at the registered budget; V4 is recorded as failed (did not learn at the
  registered budget; confirmation abandoned on the owner's instruction). The registered repair stage failed for
  every method; its one revision failed its declared sanity gate, so repair results are
  descriptive. V4 did not learn at the registered 15 epochs.
- **Not yet decided (owner):** whether the goal is kept as stated (TM must beat counting) given
  that the fixed-width data offers almost no context signal; whether to test the exploratory
  hypothesis (longer-trained coalesced TM on variable-length, letter-rich formats) on fresh
  data; which repair formulation to pre-register next; D-033.
- **Status:** recorded; decisions pending.

### D-050 Fresh-format test of the coalesced TM designed (Phase 2c)
- **Decision (user, 2026-12-13):** "Yes, design it", answering whether to design a test of the
  longer-trained coalesced TM on the unused JSON and tiny-C samples with "the TM must beat
  counting" as the goal. Superiority therefore governs this test. D-033 is not withdrawn for the
  other phases. Using `json_small_data` and `tinyc_data` is an exception to the ROADMAP "No new
  data" assumption and to the artifact-DB ground-truth convention (file content is the truth).
  Running the test is not yet approved.
- **Why:** the fixed-width formats carry almost no context signal; the exploratory url result
  (deviation 9) needs a pre-registered test on data not used to suggest it.
- **Alternatives rejected:** starting Phase 3 (repair failed for every method); switching to
  "match plus rules" now; dropping logistic regression from the comparators after seeing results.
- **Evidence:** `docs/VARIANT_RESULTS.md`; design drafted by an Opus subagent and checked against
  the runner, scorer heads, split and generator code. No method has been run on the new formats.
- **Consequences / risks:** 60 epochs is post hoc; a pass covers formats like these only and says
  nothing about repair; json_small may be too small for 60 epochs.
- **Code:** `docs/FRESH_FORMAT_STUDY.md`.
- **Status:** accepted (design); run approved in D-051.

### D-051 Fresh-format test approved for implementation and run
- **Decision (user, 2026-12-13):** "Build and run it".
- **Why:** the design of D-050 is complete and nothing has been run on the new formats.
- **Alternatives rejected:** not running it.
- **Evidence:** 161 tests pass before any run.
- **Consequences / risks:** the design is frozen with the commit that adds the code and split.
  The disclosure on the reserved formats was corrected in that commit (Prior exposure, item 6).
- **Code:** `src/datarepair/variants/fresh.py`, `scripts/fresh_report.py`, `tests/test_fresh.py`,
  `splits/split_fresh_v1.json`.
- **Status:** accepted.

### D-052 Fresh-format test outcome: Fail
- **Decision:** record the pre-registered label Fail; apply the stop rule. No decision on the
  project's next step is taken here (owner).
- **Why:** TM minus logistic regression is -0.102 [-0.186, -0.029] on json_small and
  +0.075 [+0.024, +0.125] on tinyc; a *worse* verdict on one eligible format is a Fail.
- **Alternatives rejected:** reading the pooled tie or the json_small win as support; re-running
  with other settings.
- **Evidence:** `docs/FRESH_FORMAT_RESULTS.md`; 324 task records, checksums listed there.
- **Consequences / risks:** the superiority goal is not met. V1 at 60 epochs is worse than
  logistic regression on tinyc and better on json_small, with the frozen local features. dot, ini,
  lisp and obj stay reserved; any follow-up needs a new pre-registration and owner approval.
- **Code:** `scripts/fresh_report.py`.
- **Status:** accepted.

### D-053 Phase 3 approved; scope set by interview (user, 2026-12-13)
- **Decision:** write up the current results, then run Phase 3 (locate and repair) while the
  owner is away (overnight). Answers: success is reported both as non-inferiority and as
  superiority; repair is tried both with the TM alone and as a hybrid with the template; two
  repair formulations (a learned damage model, and alignment to the template) are built and
  compared on the dev folds; all six formats count; DB corruption and hard mode, reported
  separately; coalesced TM only; dot, ini, lisp and obj stay reserved; 20 processes; local
  commits only, no push; the overview PDF is updated; uncovered decisions take the most cautious
  option and are logged. If Phase 3 fails: report it, no retuning on test data, then study the
  TM's rules and analysis.
- **Why:** repair is the project's first goal and no method has passed it.
- **Alternatives rejected:** rule study first; the Phase 6 grid first; "match" or "beat" alone.
- **Evidence:** interview of 14 questions.
- **Consequences / risks:** all six formats have been seen before, so Phase 3 is not a test on
  unseen data. More design branches raise selection effects; selection stays on dev folds.
- **Code:** to be listed in the Phase 3 design.
- **Status:** accepted.

### D-054 Phase 3 design frozen
- **Decision:** `docs/PHASE3_STUDY.md` as pre-registered. Taken under "decide, log, continue"
  (D-053), the owner may veto: (1) three pipelines, A, A+T and B, because alignment has no
  TM-alone form; (2) DB is the primary mode, hard mode gets its own secondary label; (3) a new
  variable-length template for url, ipv4, ipv6; (4) the primary reference is the best non-TM
  system, stricter than the ROADMAP's "match the template" (kept as secondary); (5) thresholds are
  chosen with dev-fold labels, the damage model is label-free; (6) ipv4 and ipv6 stop being
  confirmation formats, so none is held back; (7) a floor flag for levels where the reference is
  below 0.05; (8) the 0.01 dev damage limit is kept with its registered fallback; (9) the TM runs
  in all three pipelines once any passes the gate; (10) rates 0.1, 0.3, 0.5, cut to 0.3 only if
  the pilot projects more than 7 wall-hours.
- **Why:** see the study file, "Scope conflicts".
- **Alternatives rejected:** a full 2 x 2 design; template alone as the only reference.
- **Evidence:** drafted by an Opus subagent; one likelihood-ratio term for insertions and
  deletions corrected before the freeze.
- **Consequences / risks:** no unseen format; repair variance over TM seeds is not measured.
- **Code:** listed in the study file.
- **Status:** accepted.

### D-055 Phase 3 damage model and gate corrected before the freeze
- **Decision:** (1) pipeline A's noise model was redesigned: marginalised substitution and
  insertion terms, one rescored neighbour for indels, damage rates per character. (2) Gate S is
  computed per dev fold, not pooled. Both before any repair method had run on project data; taken
  under "decide, log, continue" (D-053).
- **Why:** the Opus pre-freeze review showed that, on made-up clean strings, EM drove the damage
  rates to 1 and pipeline A edited every row at every threshold. The pooled gate let test-fold
  comparator results affect which pipelines a TM choice could use.
- **Alternatives rejected:** freezing as written (the TM-alone arm would have been degenerate);
  dividing rates by candidate count only (still collapsed); whole-row rescoring (counts length
  once per position).
- **Evidence:** synthetic strings only; regression test
  `test_channel_does_not_collapse_on_clean_data`. Full test suite passes.
- **Consequences / risks:** `wb_counter` is overconfident out of fold and still edits many clean
  rows at low thresholds; only the dev-selected threshold guards this. No calibration constant
  was added.
- **Code:** `variants/phase3.py`, `scripts/phase3_report.py`, `docs/PHASE3_STUDY.md`.
- **Status:** accepted.

### D-056 Phase 3 gate S and reference, recorded before any full TM run
- **Result:** the reference on both dev folds is `wb_counter|A+T|1` (dev `repair_exact` 0.084 and
  0.094, damage 0.009 and 0.006, DB). Gate S: A+T passes on both folds; A fails (too few repairs);
  B fails (damage 0.10, although it repairs more, about 0.23-0.24). The TM runs in all three
  pipelines and is selectable in A+T.
- **Records:** `results/phase3/gate.md`; SHA-256 of the comparator records:
  modal `971c378c18cc8258d47ee98647fcc685cd07aeb40cc2c526a40333e0449d471c`,
  wb_counter `7d10471e0308c2fe5e79a815c5be8dea1ab62d4803a089b5b180f2d1b5944253`,
  logreg `d5f78234837bce9047262edcf8ae8da5a3b0e26aaf9ea0e4e6c8484bbef15d40`.
- **Pilot (time only):** two TM datasets, fit 60-85 s and repair 2 s each, so the compute cut does
  not apply. The pilot's records are kept and reused (seeded, identical to a rerun).
- **Status:** recorded; no setting changes follow.

### D-057 Phase 3 outcome: Fail (inferior)
- **Decision:** record the pre-registered label; apply the stop rule. Then, as approved in D-053,
  study the TM's rules (descriptive). No other phase is started.
- **Why:** the TM system repairs 0.000 of corrupted DB rows against 0.173, 0.037 and 0.012 for
  the reference at single, double and triple; the single-level lower bound is -0.197.
- **Alternatives rejected:** changing the temperature, thresholds or damage model and re-running.
- **Evidence:** `docs/PHASE3_RESULTS.md`, `docs/PHASE3_TABLES.md`.
- **Consequences / risks:** repair, the project's first goal, is not met by the TM.
- **Status:** accepted.

### D-058 Rule study plan
- **Decision:** `docs/RULE_STUDY.md`: a descriptive study of rule size and compression on cached
  Phase 3 pools, written before any rule was read.
- **Why:** readable rules are a stated secondary aim; D-053 named this as the work after a Fail.
- **Alternatives rejected:** re-training for readability (a new experiment).
- **Status:** accepted.

### D-059 Rule study corrected and claims narrowed after review
- **Date:** 2026-12-13
- **Decision:** correct the rule study so that the top-k ranking uses non-empty clauses only, rerun
  it, and narrow several Phase 3 and rule-study statements after an independent review.
- **Why:** empty clauses never fire but carried weights up to 32, so they took places among the
  top k and could understate agreement. Changing a script after seeing its output is acceptable
  here because the study is descriptive, empty clauses cannot vote so ranking them was a defect, and both outputs
  are kept (`results/phase3/rule_study_v1.md`, `rule_study.md`). No agreement figure moved by more
  than 0.02; the verdict (bar not met on any format) is unchanged.
- **Also:** the D-057 statement that repair is not met by the TM applies to this configuration
  (V1, one seed, frozen temperature; DB test folds).
- **Alternatives rejected:** disclosing the flaw without rerunning (leaves known-wrong figures).

### D-060 Calibration test drafted (design only)
- **Date:** 2026-12-13
- **Decision:** the owner asked for a calibration test to be designed. A draft is in
  `docs/CALIBRATION_STUDY.md` (drafted by an Opus subagent, checked against code and stored
  results). It is not frozen and not approved to run.
- **Why:** the post hoc reading of the Phase 3 failure (TM probabilities too flat) is untested. The
  draft separates it from a damage-model fitting failure with dev-only gates before any full run.
- **Alternatives rejected:** running a temperature sweep directly (tuning on seen data with no
  stop rule); spending dot, ini, lisp, obj now (hard mode only, at the floor).
- **Consequences / risks:** all six formats and both folds have been seen, so any result is
  exploratory and cannot change D-057. Estimated chance of reaching Match is low (10-15%, a
  judgement, not computed).
- **Status:** pending owner approval

### D-061 Calibration test frozen; run approved up to Stage 1 (user)
- **Date:** 2026-12-13
- **Decision:** the owner approved running `docs/CALIBRATION_STUDY.md` up to Stage 1 with: the
  reserved formats left unused; only M1 and M2 selectable; the 100-system reference pool with
  comparators calibrated too; a stop before Stage 2. Design and code frozen in this commit after an
  independent pre-freeze review (no blocking findings; its should-fix items applied).
- **Clarified before the freeze:** the borrowed damage model uses `logreg` under the same
  calibration method; a fold with no pipeline passing gate S counts as Fail (dev).
- **Status:** accepted

### D-062 Calibration test outcome: Fail (Stage 0), exploratory
- **Date:** 2026-12-13
- **Decision:** stop. Stage 1 and Stage 2 are not run; nothing is retuned.
- **Evidence:** fold A passed the gate (0.103 against 0.094 needed), fold B did not (0.071 against
  0.125). `docs/CALIBRATION_RESULTS.md`.
- **Consequences / risks:** label-free temperature calibration, as defined here, does not close the
  gap. Fixed sharpening (tau 0.5 and 0.25, set in advance, not selectable) repairs more in a
  diagnostic, shown at its best threshold by dev labels; it also lifts `logreg`, which stays ahead.
  Closest pre-registered reading: sharpness matters, no label-free calibration finds it. Pursuing it
  would need a new pre-registration and owner approval.
- **Status:** accepted

---

## C. Pending and planned decisions

These are not made yet. Each states the options and who should decide.

- **P-1 Review of interpretation (Opus, pivotal).** `BASELINES.md` sections 4-5 interpret results
  and propose success criteria. Per MODEL_POLICY these need an Opus review before they go into
  any write-up. Decide before Phase 2 starts.
- **P-2 (closed 2026-12-10, D-033).**
- **P-3 (closed 2026-12-10, D-034).**
- **P-4 Phase 4 hard-mode corruption generator.** Digit-for-digit substitution, deletion, insertion,
  swap and truncation from the same clean rows. Design touches evaluation integrity, so it goes
  to Opus. The shortcut probe (a model that sees only the 5-symbol flag) must be defined first.
- **P-5 (closed 2026-12-10, D-040, D-041).** Per-position TM or one shared TM with a position feature,
  encoder design, clause and threshold strategy. Opus design task, with `carryover/` as
  reference only.
- **P-6 (closed 2026-12-10, D-036, D-039).**
- **P-9 (closed 2026-12-10, D-027).**
- **P-10 (closed 2026-12-10, D-028 to D-030).** Still open from it: a tuned masked variant (waits for P-6).
- **P-11 (closed 2026-12-10, D-033).**
- **P-12 (closed 2026-12-10, D-033):** match plus readable rules first; optimisation later.
- **P-13 (closed 2026-12-10, D-039).**
---

## D. Template for new entries

```
### D-0NN Short title
- **Decision:**
- **Why:**
- **Alternatives rejected:**
- **Evidence:** (test, measurement, or "untested belief")
- **Consequences / risks:**
- **Code:** (files)
- **Status:** accepted | pending | superseded by D-0MM
```
