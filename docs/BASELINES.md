# Phase 1 baselines: results, observations and success criteria

Reference document for later write-ups and presentations. Everything here comes from the code in
`src/datarepair/` and the grid in `results/` (not committed; regenerate with the command below).

Status of interpretation: the numbers are measured. The "what it means" and "proposed criteria"
sections are working conclusions by the implementing session. They have **not** had the Opus
review that `docs/MODEL_POLICY.md` requires before a claim goes into a write-up.

## 1. Setup

- **Task.** One dataset of 100 strings of a single format, a fraction `p` corrupted. The method
  sees only the strings. It must flag bad rows, locate bad characters and restore the original.
- **Data.** 100 clean strings per format and the beta-Max mutation DBs. Ground truth is the DB
  `original_text`. Formats in scope: `date`, `time`, `isbn` (fixed width).
- **Corruption levels.** `single`, `double`, `triple` = 1, 2 or 3 mutations at separate positions
  (not consecutive: e.g. `20&88&11-09`), using substitution with one of `^ ! & $ %`, insertion and
  deletion. Single already includes insertions. 13 single mutants carry an embedded newline
  (6 date, 7 time). The paper describes consecutive-character corruptions, so these DBs may not
  be the paper's test sets (unverified).
- **Grid.** 3 formats x 3 levels x 3 rates (p = 0.1, 0.3, 0.5) x 5 seeds (1-5) x 7 baseline
  methods = 945 runs, 189 summary cells. The full run that also includes the in-sample n-gram
  variant and the four probes (section 4b) has 12 methods = 1,620 runs. Seeds change only which rows are corrupted. The 100 base rows
  are fixed per format, so spread across seeds understates real variance.
- **Reproduce.** Baselines only (sections 3 and appendix):
  `PYTHONPATH=src python -m datarepair.runner --formats date time isbn --out results`
  Everything in section 4b as well (this is the run behind the current `results/`):
  `PYTHONPATH=src python -m datarepair.runner --formats date time isbn --methods do_nothing
  position_consensus shape_template nearest_neighbour ngram_lm masked_lr masked_rf
  ngram_lm_insample probe_symbol probe_length probe_symbol_or_length probe_position_support
  --out results`
  Threshold sweep: `PYTHONPATH=src python scripts/tau_sweep.py --out results/tau_sweep`.
  Each takes about 5-10 minutes; the two scikit-learn methods dominate the run time.
- **Metrics** (`metrics.py`): detection P/R/F1 (row level), localisation P/R/F1 (character
  position level), `repair_exact` (match to the original, over corrupted rows only),
  `damage_rate` (clean rows that were changed), `edit_dist_reduction` (mean edit distance
  removed per corrupted row), `valid_rate` (outputs passing the format validator).
- **Fixed priors, not tuned.** 5% class-support threshold, n-gram order 3, add-k k = 0.1,
  threshold 0.02 for both the n-gram and masked predictors, 5 folds, seed 1. None was tuned on
  scored data.

## 2. Methods

| # | Method | Idea | Handles insertion/deletion |
|---|---|---|---|
| 1 | `do_nothing` | Return rows unchanged. Floor. | no |
| 2 | `position_consensus` | Per position, accept character classes held by at least 5% of rows. Replace unaccepted characters with the modal character; truncate or pad to modal width. | no (shifts) |
| 3 | `shape_template` | Same template and detection. Repair by minimum-cost alignment to the template. | yes |
| 4 | `nearest_neighbour` | Rows conforming to the template are "likely clean". Replace each other row with its nearest likely-clean row by edit distance. | n/a |
| 5 | `ngram_lm` | Character trigram model trained on the corrupted rows, scored leave-one-out (each row's own n-grams removed; changed 2026-12-10, see D-027). Flag characters with probability below 0.02; replace with the likeliest character given the repaired prefix; truncate if end-of-string is likeliest. | partly (truncation) |
| 6a | `masked_lr` | Mask each position, predict it from one-hot characters at all other positions with logistic regression. Out-of-fold predictions. Flag if observed probability below 0.02. | no |
| 6b | `masked_rf` | Same with a 50-tree random forest. | no |
| 7 | beta-Max / eRepair | Reference numbers from the paper only (section 6). | n/a |

## 3. Headline results (p = 0.3, mean over 5 seeds)

`repair_exact` (higher is better). Full tables with standard deviations are in the appendix.

| method | date single | time single | isbn single | date triple | time triple | isbn triple |
|---|---|---|---|---|---|---|
| do_nothing | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| position_consensus | 0.59 | 0.51 | 0.42 | 0.03 | 0.00 | 0.00 |
| shape_template | 0.59 | 0.51 | 0.42 | 0.31 | 0.18 | 0.06 |
| nearest_neighbour | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ngram_lm | 0.17 | 0.17 | 0.03 | 0.00 | 0.00 | 0.00 |
| masked_lr | 0.30 | 0.32 | 0.14 | 0.01 | 0.00 | 0.00 |
| masked_rf | 0.30 | 0.28 | 0.18 | 0.01 | 0.00 | 0.00 |

`damage_rate` (lower is better; fraction of clean rows altered):

| method | date single | time single | isbn single | date triple | time triple | isbn triple |
|---|---|---|---|---|---|---|
| position_consensus, shape_template, nearest_neighbour | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| ngram_lm | 0.51 | 0.21 | 0.98 | 0.53 | 0.28 | 0.99 |
| masked_lr | 0.36 | 0.35 | 0.75 | 0.38 | 0.35 | 0.70 |
| masked_rf | 0.53 | 0.42 | 0.53 | 0.54 | 0.45 | 0.63 |

Detection F1 is 1.00 (std 0.00) for `position_consensus`, `shape_template` and
`nearest_neighbour` in every cell. `ngram_lm` (leave-one-out) is 0.46-0.72, masked predictors 0.53-0.71.
Section 3 and the appendix were regenerated on 2026-12-10 after the n-gram change; the
in-sample n-gram numbers quoted in section 4 obs 5 are from the earlier version.

## 4. Observations

Numbered for citation in slides. Each states what was measured, then the reading.

1. **Detection on the DB corruption is solved by a trivial rule.** Three methods reach detection
   F1 = 1.00 at every level, rate and format. The cause is the corruption generator: every mutant
   contains a symbol from `^ ! & $ %`, none of which occur in clean data, and
   `test_mutation_db_loads` confirms that no mutant passes the validator. Detection here measures
   "contains an odd symbol", not format knowledge. This is the shortcut named in Phase 4.
2. **Single-character repair is capped near 0.4-0.6 for template methods.** Delimiters and
   appended junk are recoverable exactly. A corrupted digit is not: any digit is plausible, so the
   modal digit rarely equals the original. The ordering date (0.59) > time (0.51) > isbn (0.42)
   is consistent with the share of non-digit positions, but that explanation was not isolated by an
   experiment.
3. **Alignment matters once length changes.** On triple corruption `position_consensus` drops to
   0.00-0.03 exact and its edit-distance reduction goes negative (date -0.51). `shape_template`
   keeps 0.31 / 0.18 / 0.06 and a positive reduction (date +1.48). Insertions and deletions shift
   every later character, which only an alignment step handles.
4. **Whole-row replacement does not restore the original.** `nearest_neighbour` swaps in a
   different valid row. Exact repair is 0.00 everywhere. It increases edit distance on single
   corruptions (date -1.27, isbn -5.20). The output validates, but the data is wrong. This shows
   that a validity check alone is a misleading success measure (see section 6).
5. **The n-gram model detects poorly but precisely.** Precision is 0.78-1.00 when it flags, recall
   is low (detection F1 0.11-0.53). Without position information a trigram cannot tell a
   corrupted digit from a rare valid one, and a symbol in a sparse context is smoothed to a
   non-trivial probability.
6. **Classical masked predictors damage clean data.** `masked_lr` alters 35-75% of clean rows and
   `masked_rf` 42-63%. All of this damage is concentrated on digit positions: in a diagnostic on
   date/single/p=0.3/seed 1, delimiter positions and the fixed `20` prefix had zero false
   positives, digit positions had 7-13% each. With about 80 training rows per fold a random digit
   is unpredictable, so valid digits look improbable under the fixed 0.02 threshold. No bug was
   found. Predictions are out-of-fold, tested by `test_masked_predictions_are_out_of_fold`.
   A learned method must control this failure mode, because changing good data is worse than
   leaving bad data alone.
7. **Exact-match repair stays near zero for every method on triple corruption except
   `shape_template`.** Three consecutive mutations remove most of the recoverable information.
8. **Corruption rate effect on `shape_template` is mixed.** Date single: exact repair 0.54, 0.59,
   0.64 at p = 0.1, 0.3, 0.5. Date triple: 0.30, 0.31, 0.17. Damage stays 0.00. I tested one
   explanation, that injected symbols leak into the learned template at high p, and it explains
   little: a symbol class was accepted at a position in only 1 of 5 seeds at p = 0.5 and in none
   at p = 0.1 or 0.3. The drop at triple / p = 0.5 is **not diagnosed**.
9. **Variance across seeds is small on the template methods** (standard deviation 0.00 for
   detection) and larger on `ngram_lm` (up to 0.11). Because the 100 base rows are fixed, treat
   these spreads as a lower bound.
10. **Reference-metric mismatch.** The paper's "repaired" appears to mean "output accepted by
    the validator". Our `valid_rate` is the comparable number, `repair_exact` is not. For example
    `nearest_neighbour` has a high valid rate and 0.00 exact repair.

### 4a. Review corrections (Opus review, 2026-12-07)

An independent review re-ran the grid (685 of 685 sampled runs reproduced) and rechecked each
observation. The numbers stand. Several explanations do not. Treat these corrections as
overriding the text of section 4 above. Items marked *verified* were re-checked by the
implementing session; items marked *reported* are the reviewer's claim, not yet re-checked.

| Obs | Status | Correction |
|---|---|---|
| 1 | partly | The shortcut is "contains `^!&$%` OR length differs from modal", not "contains a symbol". The template flags equal this rule on 4500/4500 rows *(verified)*. 2-14% of double/triple mutants contain no symbol *(verified: up to 14/100 at double)*. Symbol-only F1 at p = 0.3 is 1.00 on single, 0.85-1.00 across seeds on double/triple *(verified)*. The three template-based methods share one detector, so this is one result, not three. |
| 2 | partly | Figures correct. "Capped" is too strong, and the non-digit-share explanation is doubtful: *(reported)* date has the lowest delimiter share of the three yet the highest exact repair. Better explanation *(reported)*: repair depends on the mix of mutation types and on how often the modal fill digit is right (date positions 0-1 are always `20`). Estimated bounds from a leave-one-out field model: about 0.63 / 0.55 / 0.46 against observed 0.59 / 0.51 / 0.42. |
| 3 | supported | Soften "only an alignment step handles it". |
| 4 | supported | Exact = 0 is structural: all 100 originals are unique and a corrupted row's original is absent from the dataset. Mark nearest-neighbour localisation as N/A: it supplies no suspects, so they default to every changed position *(verified from code)*. |
| 5 | explanation disputed; **fixed** | *(verified 2026-12-10)* `ngram_lm` trained on the same rows it scored, so each row's own symbol trigram was in the counts. Now leave-one-out: recall 0.85-1.00 and F1 0.46-0.72 at p = 0.3 (reviewer reported 0.89-1.00). Damage rises sharply as a side effect (see 4b). This is a baseline asymmetry (the masked predictors are out-of-fold). `ngram_lm` numbers must not be used as a bar until fixed. Precision 0.78-1.00 holds only at p = 0.3. |
| 6 | explanation corrected | Damage figures correct. *(verified 2026-12-10, see 4b)* A well-calibrated predictor gives an unpredictable digit about 0.1 probability, so the 0.02 threshold alone would not cause this. The cause looks like overconfident probabilities: RF damage is flat from threshold 0.005 to 0.02 (exact-zero probabilities); LR damage drops to 1-2% at 0.005. Report as configuration-specific, with a threshold-sensitivity table. |
| 7 | partly | Triple mutations are not consecutive *(verified)*. *(reported)* With a clean template, alignment recovers 0.33 / 0.18 / 0.08 on triple, so the other methods fail for lack of alignment, not for lack of recoverable information. |
| 8 | now diagnosed | The symbol-leak hypothesis was wrong: it tested for extra symbol classes. The template instead accepts the **digit class at delimiter slots** (date position 4 in 5 of 5 seeds, position 7 in 4 of 5; time positions 2 and 5 in 4-5 of 5) at triple, p = 0.5 *(verified)*. Same-length shifted mutants push digits into those slots above the 5% support threshold. *(reported)* With a clean template the same rows repair at 0.32 vs 0.17 (date). The single-level rise 0.54 to 0.64 is within noise (SD about 0.15 at p = 0.1). |
| 9 | partly | Detection SD is tiny, but repair SD reaches 0.21 at p = 0.1 and n-gram detection SD up to 0.26 *(reported)*. Seeds are not independent replicates. |
| 10 | partly | Our `valid_rate` includes clean rows (do-nothing scores 0.70), so it is not comparable to the paper. *(verified 2026-12-10)* On corrupted rows only, the template methods and nearest neighbour reach about 0.9-1.00, which matches beta-Max's 50/50 on these formats: validity does not discriminate methods here. `valid_rate_corrupted` added and verified 2026-12-10 (see 4b). |

Additional findings *(reported)*:

- All 45 datasets of a format share the same 100 base strings. At p = 0.3, the 150 corrupted
  instances over five seeds are only about 82 distinct mutants. Tuning on any seed, level or rate
  therefore leaks into the others. Any held-out split must be made at the base-string level, or on
  a separate dev format.
- The data has almost no cross-position structure (only 5 of 100 ISBNs have a valid checksum).
  Digit-for-digit substitution cannot be detected on isbn. Detectability ceilings for digit
  substitution are roughly 0.54 (date), 0.40 (time), 0.00 (isbn).
- A Phase 2 model that sees one row's other positions reduces to the template on the DB
  corruption. The honest claim there is "matches the template and yields readable rules", not
  "beats".

### 4b. Follow-up measurements (2026-12-10)

All numbers here were produced by this session's code and grid (`results/`, `results/tau_sweep/`)
and are *verified*. Sentences that interpret them are the implementing session's reading and have
not been reviewed; they are marked *(reading)*. p = 0.3, mean over seeds 1-5.

**N-gram: in-sample vs leave-one-out.** Cells are detection recall / detection F1 / damage rate.

| version | level | date | time | isbn |
|---|---|---|---|---|
| in-sample (old) | single | 0.28 / 0.41 / 0.03 | 0.06 / 0.11 / 0.00 | 0.07 / 0.12 / 0.00 |
| in-sample (old) | triple | 0.39 / 0.53 / 0.03 | 0.09 / 0.17 / 0.00 | 0.07 / 0.12 / 0.00 |
| leave-one-out (new) | single | 0.93 / 0.60 / 0.51 | 0.85 / 0.72 / 0.21 | 1.00 / 0.47 / 0.98 |
| leave-one-out (new) | triple | 0.91 / 0.58 / 0.53 | 0.93 / 0.72 / 0.28 | 0.99 / 0.46 / 0.99 |

Leave-one-out removes the self-vouching effect, so recall rises to 0.85-1.00, as the review
predicted. It also removes the protection that every *clean* row's rare trigrams had: damage rises
to 0.21-0.99. On isbn almost every two-digit context is rare, so nearly every clean row is
flagged. Neither version is a good repairer. The leave-one-out version is kept as the baseline
because it is consistent with the out-of-fold masked predictors (D-027). Detection precision
across rates is 0.10-0.76 and is bounded by the corruption rate, so the earlier precision claim
"0.78-1.00" no longer holds.

**Masked predictors: threshold sensitivity.** Cells are damage rate / exact repair at thresholds
0.005, 0.01, 0.02 (the fixed value), 0.05. This is a sensitivity analysis, not tuning.

| method | level | format | 0.005 | 0.01 | 0.02 | 0.05 |
|---|---|---|---|---|---|---|
| masked_lr | single | date | 0.02 / 0.45 | 0.09 / 0.45 | 0.36 / 0.30 | 0.80 / 0.07 |
| masked_lr | single | time | 0.02 / 0.45 | 0.13 / 0.47 | 0.35 / 0.32 | 0.81 / 0.13 |
| masked_lr | single | isbn | 0.01 / 0.34 | 0.22 / 0.29 | 0.75 / 0.14 | 1.00 / 0.00 |
| masked_lr | triple | date | 0.03 / 0.02 | 0.10 / 0.02 | 0.38 / 0.01 | 0.82 / 0.01 |
| masked_lr | triple | time | 0.00 / 0.01 | 0.09 / 0.01 | 0.35 / 0.00 | 0.83 / 0.00 |
| masked_lr | triple | isbn | 0.01 / 0.00 | 0.23 / 0.00 | 0.70 / 0.00 | 1.00 / 0.00 |
| masked_rf | single | date | 0.52 / 0.30 | 0.52 / 0.30 | 0.53 / 0.30 | 0.84 / 0.07 |
| masked_rf | single | time | 0.42 / 0.28 | 0.42 / 0.28 | 0.42 / 0.28 | 0.90 / 0.09 |
| masked_rf | single | isbn | 0.53 / 0.18 | 0.53 / 0.18 | 0.53 / 0.18 | 0.97 / 0.01 |
| masked_rf | triple | date | 0.54 / 0.01 | 0.54 / 0.01 | 0.54 / 0.01 | 0.88 / 0.00 |
| masked_rf | triple | time | 0.45 / 0.00 | 0.45 / 0.00 | 0.45 / 0.00 | 0.87 / 0.00 |
| masked_rf | triple | isbn | 0.63 / 0.00 | 0.63 / 0.00 | 0.63 / 0.00 | 0.97 / 0.00 |

- Random forest damage is identical from 0.005 to 0.02: its probabilities are exactly zero for
  many valid characters, so no threshold in that range helps. This confirms the review.
- Logistic regression damage falls to 0.00-0.03 at 0.005, and exact repair rises to 0.34-0.45 on
  single (still below `shape_template`'s 0.42-0.59). This also confirms the review: the damage at
  0.02 is a calibration and threshold effect, not an inherent limit of masked prediction.
- The threshold stays at 0.02. Picking 0.005 from this table would be tuning on scored rows.

**Probes (detection only).** Range of detection F1 over date / time / isbn.

| probe | single | double | triple |
|---|---|---|---|
| `probe_symbol` | 1.00-1.00 | 0.90-0.95 | 0.97-0.99 |
| `probe_length` | 0.15-0.30 | 0.75-0.85 | 0.85-0.89 |
| `probe_symbol_or_length` | 1.00-1.00 | 1.00-1.00 | 1.00-1.00 |
| `probe_position_support` | 0.96-0.98 | 0.92-1.00 | 0.95-1.00 |

- `probe_symbol_or_length` scores 1.00 in every cell and equals the template methods' flags.
- `probe_position_support` uses **no** knowledge of the corruption generator and still reaches
  0.92-1.00 on the DB corruption. *(reading)* Any character that is rare at its position betrays
  a mutant, so detection on this data appears not to need a learned model.
- `probe_length` alone gets 0.15-0.30 on single and 0.75-0.89 on double/triple.

**New metrics.** Left block: `row_accuracy` (fraction of *all* rows equal to the original; do
nothing = 0.70). Right block: `valid_rate_corrupted` (validator acceptance over corrupted rows only).
Columns: single date / time / isbn, then triple date / time / isbn.

| method | ra s-date | ra s-time | ra s-isbn | ra t-date | ra t-time | ra t-isbn | vc s-date | vc s-time | vc s-isbn | vc t-date | vc t-time | vc t-isbn |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| do_nothing | 0.70 | 0.70 | 0.70 | 0.70 | 0.70 | 0.70 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| position_consensus | 0.88 | 0.85 | 0.83 | 0.71 | 0.70 | 0.70 | 1.00 | 1.00 | 1.00 | 0.83 | 1.00 | 1.00 |
| shape_template | 0.88 | 0.85 | 0.83 | 0.79 | 0.75 | 0.72 | 1.00 | 1.00 | 1.00 | 0.91 | 1.00 | 1.00 |
| nearest_neighbour | 0.70 | 0.70 | 0.70 | 0.70 | 0.70 | 0.70 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| ngram_lm | 0.39 | 0.60 | 0.02 | 0.33 | 0.50 | 0.01 | 0.43 | 0.65 | 0.31 | 0.01 | 0.13 | 0.05 |
| masked_lr | 0.54 | 0.55 | 0.22 | 0.44 | 0.45 | 0.21 | 0.95 | 0.93 | 0.99 | 0.16 | 0.23 | 0.16 |
| masked_rf | 0.42 | 0.49 | 0.38 | 0.32 | 0.38 | 0.26 | 0.90 | 0.90 | 0.87 | 0.13 | 0.15 | 0.14 |

- *(reading)* **Only the two template methods beat doing nothing on row accuracy.** `shape_template` reaches
  0.72-0.88. `nearest_neighbour` exactly equals the floor (0.70), and `ngram_lm`, `masked_lr` and
  `masked_rf` fall below it, so applying them makes the dataset worse overall.
- `valid_rate_corrupted` reproduces the review: the template methods and nearest neighbour reach
  1.00 except `shape_template` on date triple (0.91) and `position_consensus` there (0.83).
  Validator acceptance does not separate methods here and is not a usable headline metric.
- The Phase 3 bar in section 5 is unchanged: `shape_template` is the best exact repair in every
  format and level, including double (0.28 / 0.28 / 0.20).

## 5. Success criteria derived from the baselines

> **Approved criteria (user decision, 2026-12-10).** Phases 2-5 aim to **match** the best
> baseline and produce readable rules; no phase claims to beat a baseline. The binding wording is
> in `ROADMAP.md` ("Success criteria: match first, improve later" and each phase's exit).
> Superiority claims move to the optimisation stage after Phase 6. The bar table below is still
> the reference for "match". The two proposal lists further down are kept as history only: the
> 2026-12-06 list was superseded by the review, and the review's list was adopted in modified
> (match-only) form.

**The bar to clear** (best baseline per cell, p = 0.3, mean over seeds):

| cell | best exact repair | method | damage of that method |
|---|---|---|---|
| date single | 0.59 | position_consensus / shape_template | 0.00 |
| time single | 0.51 | position_consensus / shape_template | 0.00 |
| isbn single | 0.42 | position_consensus / shape_template | 0.00 |
| date triple | 0.31 | shape_template | 0.00 |
| time triple | 0.18 | shape_template | 0.00 |
| isbn triple | 0.06 | shape_template | 0.00 |

**Problem with the existing roadmap exit criterion (important; confirmed by review, see 4a).** Phase 2 says "detection beats
baselines 2-5 at 30% corruption". On the DB corruption three baselines already score F1 = 1.00,
so no method can beat them. The criterion as written is unattainable. Proposed restatement:

- **Phase 2 (DB corruption):** detection F1 at least 0.95, with damage rate at most 0.02, and the
  learned signature must be readable as rules. A "beat" claim is made only on hard mode.
- **Phase 3 (repair):** `repair_exact` not below the best baseline in each cell above (paired
  across seeds), damage rate at most 0.02. Beating the baseline on triple (0.31 / 0.18 / 0.06)
  is the more informative target.
- **Phase 4 (hard mode):** the model must clearly beat a probe that sees only "contains one of
  `^ ! & $ %`". The template baselines must be re-run on the harder corruption, and their ordering
  may change. Expect all methods to degrade, and report it.
- **Always:** damage rate is a hard constraint, not a secondary metric. Two baselines show how
  easily repair methods damage clean rows.

These thresholds are proposals. Setting the final criteria is a "what do results mean / claims"
decision and goes to Opus review before it is fixed in the roadmap.

**Superseded by the review (2026-12-07); adopted in match-only form on 2026-12-10 (see ROADMAP).** The review found
the proposals above untestable as written: five seeds share the same 100 base strings, so
"paired across seeds" has almost no power, "not below baseline" needs a non-inferiority margin,
and a probe that sees only the five symbols scores zero by construction on symbol-free hard mode.
The review's wording (history; the superiority parts now belong to the optimisation stage):

- **Phase 2:** (i) sanity gate on DB corruption: detection F1 at least 0.95 and damage at most
  0.02, stating that the symbol-or-length rule also passes it; (ii) the extracted rules alone
  reproduce at least 95% of the model's row flags; (iii) evidence claim on hard-mode corruption at
  p = 0.3: detection F1 exceeds the best of {length-only, per-position support, leave-one-out
  n-gram} by at least 0.05 on date and time, paired bootstrap over base strings, 95% CI excluding
  0; isbn digit substitution reported as a negative control.
- **Phase 3:** `repair_exact` non-inferior to `shape_template` with margin 0.05, pooled over
  formats per level (one-sided paired bootstrap over distinct mutants); damage at most 0.02 with
  upper 95% bound at most 0.04; report the clean-template ceiling next to each number;
  superiority only where the CI excludes 0.
- **Phase 4:** no symbol alphabet; length-preserving and length-changing operations reported
  separately; the model must beat the symbol-or-length rule and the per-position support probe as
  in Phase 2 (iii); each score shown as a fraction of the format's detectability ceiling.
- **Added 2026-12-10:** `probe_position_support` (detection F1 0.92-1.00 on the DB corruption,
  no generator knowledge) is the reference detector any Phase 4 "beat" claim must clear.

## 6. Paper reference numbers (baseline 7)

Source: `data/betaMax-paper-Lisensed/ASE_beta_max_repairer.pdf` ("Maximal Format-Free Data
Repair"), text extracted and key figures spot-checked against the extracted text.

- **Headline:** beta-Max repairs **86.9% (782/900)** of corrupt records, eRepair **60.2%
  (542/900)**, Table 2, 50 test records per format and level, 300 s timeout per record. The earlier
  roadmap value of 83% was wrong and has been corrected.
- **Definition:** "repaired" is not defined explicitly. Algorithm 4 returns a candidate when the
  oracle (validator) accepts it. The paper does not compare repairs with the original string.
  Exact match, RecO, RecB, BR and OR do not appear in the paper (they come from the artifact
  scripts).
- **Quality over repaired records only:** mean Levenshtein distance 2.61 (beta-Max) vs 1.82
  (eRepair); data recovery 91% vs 93%.
- **Per-format repaired counts of 50 (single / double / triple):**

| format | beta-Max | eRepair |
|---|---|---|
| date | 50 / 50 / 50 | 15 / 11 / 9 |
| time | 50 / 50 / 50 | 19 / 13 / 10 |
| isbn | 50 / 50 / 50 | 50 / 50 / 37 |

- **Not in the paper:** ddmax numbers, pathfile results, seeds or repetitions, whether a timeout
  counts as a failure, JSON repaired counts.
- **Comparison caveat.** The paper's corruption and metric differ from ours (validator
  acceptance, a 50/50 split of 100 strings, repaired records only). Use it as context, never as a
  like-for-like row in our results table. Compare against our `valid_rate` if a number is needed.

## 7. Limitations of this evidence

- 100 base strings per format, fixed across seeds. Seed spread underestimates variance.
- Only date, time and isbn. ipv4, ipv6, url and pathfile are Phase 5.
- All corruption is the DB symbol injection, so every detection result is shortcut-prone
  (observation 1).
- No hyperparameter tuning was done. The masked predictors in particular might behave differently
  with a tuned threshold. That would need a held-out split of the dataset, never the scored rows.
- No statistical tests yet. Comparisons above are on means with standard deviation only.
- The explanation of section 4 observation 2 is untested (the reviewer's alternative is also
  only reported). Observation 8 is now diagnosed (section 4a).

## 8. Suggested slide outline

1. Problem: learn a format from the data, repair what deviates.
2. Setup: data, corruption levels, metrics (section 1).
3. Baselines in one table (section 2).
4. Headline: detection looks solved, and why that is a warning (obs 1).
5. Repair ceiling and the value of alignment (obs 2, 3; section 3 tables).
6. Failure modes: whole-row swap (obs 4), damage from classical predictors (obs 6).
7. Success criteria for the learned model (section 5): match first, improve later; why the original exit criterion was unattainable.
8. Where the field stands: paper reference (section 6) and the metric mismatch.
9. Next: hard-mode corruption (Phase 4) and the signature learner (Phase 2).

## Appendix: full tables, p = 0.3, mean ± standard deviation over seeds 1-5

Regenerated 2026-12-10 from `results/summary.csv` (leave-one-out `ngram_lm`). Rows are baseline
methods (probes and the in-sample n-gram are in section 4b). Columns are formats. One block per
mutation level.

### detect_f1

**single**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| shape_template | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.60 ± 0.03 | 0.72 ± 0.06 | 0.47 ± 0.00 |
| masked_lr | 0.69 ± 0.03 | 0.68 ± 0.06 | 0.53 ± 0.01 |
| masked_rf | 0.60 ± 0.03 | 0.63 ± 0.05 | 0.60 ± 0.03 |

**double**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| shape_template | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.58 ± 0.03 | 0.70 ± 0.05 | 0.47 ± 0.00 |
| masked_lr | 0.68 ± 0.05 | 0.69 ± 0.03 | 0.54 ± 0.01 |
| masked_rf | 0.62 ± 0.04 | 0.66 ± 0.03 | 0.59 ± 0.02 |

**triple**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| shape_template | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.58 ± 0.02 | 0.72 ± 0.04 | 0.46 ± 0.01 |
| masked_lr | 0.69 ± 0.04 | 0.71 ± 0.02 | 0.55 ± 0.01 |
| masked_rf | 0.61 ± 0.03 | 0.65 ± 0.02 | 0.58 ± 0.01 |

### locate_f1

**single**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.99 ± 0.01 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| shape_template | 0.99 ± 0.01 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| nearest_neighbour | 0.51 ± 0.03 | 0.48 ± 0.01 | 0.24 ± 0.00 |
| ngram_lm | 0.19 ± 0.02 | 0.58 ± 0.04 | 0.10 ± 0.01 |
| masked_lr | 0.54 ± 0.02 | 0.53 ± 0.04 | 0.32 ± 0.01 |
| masked_rf | 0.44 ± 0.03 | 0.53 ± 0.06 | 0.39 ± 0.03 |

**double**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.57 ± 0.01 | 0.64 ± 0.02 | 0.52 ± 0.04 |
| shape_template | 0.83 ± 0.05 | 0.87 ± 0.03 | 0.84 ± 0.06 |
| nearest_neighbour | 0.62 ± 0.03 | 0.63 ± 0.02 | 0.38 ± 0.01 |
| ngram_lm | 0.26 ± 0.03 | 0.50 ± 0.04 | 0.15 ± 0.01 |
| masked_lr | 0.47 ± 0.03 | 0.48 ± 0.03 | 0.33 ± 0.03 |
| masked_rf | 0.41 ± 0.03 | 0.44 ± 0.04 | 0.35 ± 0.04 |

**triple**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.61 ± 0.06 | 0.67 ± 0.01 | 0.63 ± 0.03 |
| shape_template | 0.88 ± 0.03 | 0.90 ± 0.03 | 0.83 ± 0.03 |
| nearest_neighbour | 0.70 ± 0.03 | 0.70 ± 0.01 | 0.47 ± 0.01 |
| ngram_lm | 0.29 ± 0.03 | 0.50 ± 0.03 | 0.18 ± 0.01 |
| masked_lr | 0.49 ± 0.05 | 0.53 ± 0.03 | 0.41 ± 0.04 |
| masked_rf | 0.43 ± 0.05 | 0.48 ± 0.05 | 0.42 ± 0.04 |

### repair_exact

**single**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.59 ± 0.05 | 0.51 ± 0.09 | 0.42 ± 0.07 |
| shape_template | 0.59 ± 0.05 | 0.51 ± 0.09 | 0.42 ± 0.07 |
| nearest_neighbour | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| ngram_lm | 0.17 ± 0.06 | 0.17 ± 0.07 | 0.03 ± 0.01 |
| masked_lr | 0.30 ± 0.02 | 0.32 ± 0.04 | 0.14 ± 0.07 |
| masked_rf | 0.30 ± 0.03 | 0.28 ± 0.07 | 0.18 ± 0.03 |

**double**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.05 ± 0.04 | 0.05 ± 0.03 | 0.00 ± 0.00 |
| shape_template | 0.28 ± 0.11 | 0.28 ± 0.08 | 0.20 ± 0.02 |
| nearest_neighbour | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| ngram_lm | 0.00 ± 0.00 | 0.01 ± 0.01 | 0.00 ± 0.00 |
| masked_lr | 0.07 ± 0.02 | 0.03 ± 0.02 | 0.00 ± 0.00 |
| masked_rf | 0.04 ± 0.01 | 0.03 ± 0.03 | 0.00 ± 0.00 |

**triple**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.03 ± 0.02 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| shape_template | 0.31 ± 0.05 | 0.18 ± 0.06 | 0.06 ± 0.04 |
| nearest_neighbour | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| ngram_lm | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| masked_lr | 0.01 ± 0.03 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| masked_rf | 0.01 ± 0.02 | 0.00 ± 0.00 | 0.00 ± 0.00 |

### damage_rate

**single**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| shape_template | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| nearest_neighbour | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| ngram_lm | 0.51 ± 0.02 | 0.21 ± 0.03 | 0.98 ± 0.02 |
| masked_lr | 0.36 ± 0.02 | 0.35 ± 0.06 | 0.75 ± 0.02 |
| masked_rf | 0.53 ± 0.04 | 0.42 ± 0.05 | 0.53 ± 0.10 |

**double**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| shape_template | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| nearest_neighbour | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| ngram_lm | 0.55 ± 0.05 | 0.26 ± 0.02 | 0.98 ± 0.01 |
| masked_lr | 0.39 ± 0.07 | 0.39 ± 0.05 | 0.73 ± 0.04 |
| masked_rf | 0.53 ± 0.10 | 0.45 ± 0.06 | 0.61 ± 0.05 |

**triple**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| shape_template | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| nearest_neighbour | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| ngram_lm | 0.53 ± 0.05 | 0.28 ± 0.03 | 0.99 ± 0.02 |
| masked_lr | 0.38 ± 0.09 | 0.35 ± 0.04 | 0.70 ± 0.04 |
| masked_rf | 0.54 ± 0.07 | 0.45 ± 0.04 | 0.63 ± 0.04 |

### edit_dist_reduction

**single**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.61 ± 0.07 | 0.58 ± 0.08 | 0.42 ± 0.07 |
| shape_template | 0.61 ± 0.07 | 0.58 ± 0.08 | 0.42 ± 0.07 |
| nearest_neighbour | -1.27 ± 0.09 | -1.63 ± 0.05 | -5.20 ± 0.13 |
| ngram_lm | -1.57 ± 0.41 | -0.12 ± 0.10 | -4.64 ± 0.61 |
| masked_lr | 0.07 ± 0.02 | 0.13 ± 0.13 | -0.74 ± 0.11 |
| masked_rf | -0.06 ± 0.09 | 0.13 ± 0.17 | -0.30 ± 0.15 |

**double**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | -1.03 ± 0.28 | -0.89 ± 0.46 | -1.71 ± 0.26 |
| shape_template | 0.75 ± 0.16 | 0.71 ± 0.19 | 0.53 ± 0.15 |
| nearest_neighbour | -0.51 ± 0.15 | -1.01 ± 0.08 | -4.45 ± 0.17 |
| ngram_lm | -1.31 ± 0.31 | -0.73 ± 0.25 | -3.92 ± 0.33 |
| masked_lr | -0.43 ± 0.34 | -0.52 ± 0.12 | -1.54 ± 0.21 |
| masked_rf | -0.59 ± 0.25 | -0.93 ± 0.18 | -1.37 ± 0.21 |

**triple**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | -0.51 ± 0.38 | -0.33 ± 0.10 | -1.59 ± 0.10 |
| shape_template | 1.48 ± 0.33 | 1.42 ± 0.17 | 0.56 ± 0.17 |
| nearest_neighbour | 0.21 ± 0.17 | -0.39 ± 0.11 | -3.83 ± 0.13 |
| ngram_lm | -1.06 ± 0.19 | -0.48 ± 0.11 | -4.15 ± 0.57 |
| masked_lr | -0.41 ± 0.33 | -0.29 ± 0.09 | -1.33 ± 0.30 |
| masked_rf | -0.59 ± 0.36 | -0.53 ± 0.23 | -1.23 ± 0.29 |

### valid_rate

**single**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| position_consensus | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| shape_template | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.56 ± 0.05 | 0.88 ± 0.03 | 0.33 ± 0.04 |
| masked_lr | 0.98 ± 0.02 | 0.98 ± 0.02 | 1.00 ± 0.01 |
| masked_rf | 0.96 ± 0.02 | 0.96 ± 0.04 | 0.96 ± 0.04 |

**double**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| position_consensus | 0.90 ± 0.10 | 0.96 ± 0.09 | 0.96 ± 0.08 |
| shape_template | 0.98 ± 0.02 | 1.00 ± 0.01 | 0.98 ± 0.04 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.44 ± 0.06 | 0.73 ± 0.03 | 0.24 ± 0.02 |
| masked_lr | 0.79 ± 0.02 | 0.78 ± 0.02 | 0.76 ± 0.01 |
| masked_rf | 0.78 ± 0.02 | 0.77 ± 0.01 | 0.75 ± 0.01 |

**triple**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| position_consensus | 0.95 ± 0.11 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| shape_template | 0.97 ± 0.06 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.42 ± 0.03 | 0.71 ± 0.01 | 0.23 ± 0.03 |
| masked_lr | 0.75 ± 0.02 | 0.77 ± 0.03 | 0.75 ± 0.02 |
| masked_rf | 0.74 ± 0.02 | 0.75 ± 0.02 | 0.74 ± 0.02 |

### valid_rate_corrupted

**single**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| shape_template | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.43 ± 0.06 | 0.65 ± 0.08 | 0.31 ± 0.08 |
| masked_lr | 0.95 ± 0.05 | 0.93 ± 0.08 | 0.99 ± 0.03 |
| masked_rf | 0.90 ± 0.04 | 0.90 ± 0.09 | 0.87 ± 0.12 |

**double**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.65 ± 0.32 | 0.87 ± 0.30 | 0.88 ± 0.27 |
| shape_template | 0.95 ± 0.05 | 0.99 ± 0.03 | 0.94 ± 0.13 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.08 ± 0.08 | 0.17 ± 0.06 | 0.09 ± 0.06 |
| masked_lr | 0.30 ± 0.08 | 0.27 ± 0.05 | 0.21 ± 0.03 |
| masked_rf | 0.27 ± 0.08 | 0.25 ± 0.02 | 0.18 ± 0.03 |

**triple**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| position_consensus | 0.83 ± 0.37 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| shape_template | 0.91 ± 0.19 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| nearest_neighbour | 1.00 ± 0.00 | 1.00 ± 0.00 | 1.00 ± 0.00 |
| ngram_lm | 0.01 ± 0.02 | 0.13 ± 0.05 | 0.05 ± 0.04 |
| masked_lr | 0.16 ± 0.08 | 0.23 ± 0.10 | 0.16 ± 0.08 |
| masked_rf | 0.13 ± 0.08 | 0.15 ± 0.07 | 0.14 ± 0.06 |

### row_accuracy

**single**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| position_consensus | 0.88 ± 0.02 | 0.85 ± 0.03 | 0.83 ± 0.02 |
| shape_template | 0.88 ± 0.02 | 0.85 ± 0.03 | 0.83 ± 0.02 |
| nearest_neighbour | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| ngram_lm | 0.39 ± 0.02 | 0.60 ± 0.02 | 0.02 ± 0.01 |
| masked_lr | 0.54 ± 0.01 | 0.55 ± 0.05 | 0.22 ± 0.03 |
| masked_rf | 0.42 ± 0.03 | 0.49 ± 0.03 | 0.38 ± 0.07 |

**double**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| position_consensus | 0.72 ± 0.01 | 0.71 ± 0.01 | 0.70 ± 0.00 |
| shape_template | 0.78 ± 0.03 | 0.78 ± 0.02 | 0.76 ± 0.01 |
| nearest_neighbour | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| ngram_lm | 0.32 ± 0.03 | 0.52 ± 0.02 | 0.02 ± 0.01 |
| masked_lr | 0.45 ± 0.04 | 0.44 ± 0.04 | 0.19 ± 0.03 |
| masked_rf | 0.34 ± 0.07 | 0.40 ± 0.05 | 0.28 ± 0.04 |

**triple**

| method | date | time | isbn |
|---|---|---|---|
| do_nothing | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| position_consensus | 0.71 ± 0.01 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| shape_template | 0.79 ± 0.02 | 0.75 ± 0.02 | 0.72 ± 0.01 |
| nearest_neighbour | 0.70 ± 0.00 | 0.70 ± 0.00 | 0.70 ± 0.00 |
| ngram_lm | 0.33 ± 0.04 | 0.50 ± 0.02 | 0.01 ± 0.01 |
| masked_lr | 0.44 ± 0.07 | 0.45 ± 0.03 | 0.21 ± 0.02 |
| masked_rf | 0.32 ± 0.06 | 0.38 ± 0.03 | 0.26 ± 0.03 |
