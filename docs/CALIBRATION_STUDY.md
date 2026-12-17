# Calibration test (Phase 3 follow-up): pre-registration

Status: **frozen 2026-12-13** (D-061). The owner approved running it up to and including Stage 1,
with the four recommendations under "Open decisions". Stage 2 is not approved. The design and code
were committed together before any calibrated run on study data. Recorded first as a draft (D-060).

## Question in one paragraph

Phase 3 failed (D-057): the TM system repaired 0 of 4,860 corrupted test rows. One post hoc
reading, not tested, is that the TM's probabilities are too flat. A damaged character costs the
TM 4.5 nats of surprisal on average, against 7.3 for `logreg` and 9.3 for `wb_counter`
(`results/phase3/diag.md`). That is too little to pay for the cost of an edit. So the learned
damage model settles on rates near 0, and the TM never edits. This test asks two questions, in
order:

- **H1 (does it repair?)** With its probabilities recalibrated without labels, does the TM
  repair corrupted rows at all?
- **H2 (does it match?)** If so, does it reach the Phase 3 bar: non-inferior (margin 0.05) to the
  best non-TM system, which here also gets the same calibration?

## What we expect, stated before any run

**H1 is plausible. H2 is unlikely.** Our estimate: about a 50-65% chance that the TM repairs a
noticeable share of rows (dev single-level `repair_exact` of 0.05 or more), and about 10-15% that
the primary label is Match or better. The reasons follow.

1. **Calibration changes how sure the scorer is, not what it prefers.** A temperature is a
   monotone rescaling at each position. Several things therefore stay the same:
   - the character the TM writes in a substitution or insertion (always its top choice);
   - all of pipeline B, which only takes the top choice (B is left out of this study);
   - in large part, which positions look most surprising. The TM puts the damaged position
     among its three most surprising in 159 of 180 rows; `logreg` does so in 173 and
     `wb_counter` in 175. Calibration will not close that gap.
2. **A TM as good as `logreg` would still fail.** `logreg`, in the same pipeline at its own best
   setting, repaired 0.118 at the single level on the test folds, against the reference's 0.173
   (PHASE3_TABLES, secondary 3). That is -0.055, beyond the 0.05 margin before any confidence
   interval. In masked prediction V1 is at best level with `logreg` (G1: +0.083 nats, same top-1).
   A well-calibrated TM is therefore most likely to land near `logreg`, which is a Fail.
3. **The reference wins partly by being overconfident.** `wb_counter` gives damaged characters
   the highest surprisal (9.3 nats), but it also edits clean rows at low thresholds (D-055). Proper
   calibration moves a model away from that behaviour. Calibrating the comparators may also raise
   the bar.
4. **Plain calibration probably points the wrong way.** A temperature fitted by likelihood on the
   observed, corrupted characters must give the injected symbols reasonable probability. So it will
   probably flatten the TM (temperature at or above the frozen one). Method M2 below is designed
   to resist this; M1 is kept as the direct test of the plain reading.

## Competing explanations, and how the design separates them

| Cause of zero repair | Evidence so far | How this test probes it |
|---|---|---|
| **C1, calibration (the hypothesis).** The TM's odd-character probabilities are too high | Surprisal at damaged characters: 4.5 nats (TM), 7.3, 9.3 | Calibration methods M1, M2; fixed sharpening as a dose-response check (Stage 0) |
| **C2, damage-model fitting.** EM settles at a low-damage fixed point, and the effect feeds itself | TM rates: r_sub about 0 on every format, all rates about 0 on url. `logreg` 0.0005-0.011 and `wb_counter` 0.004-0.037 (stored records, DB) | Stage 0 runs the TM scorer with the damage model borrowed from `logreg` on the same rows (label-free) |
| **C3, candidate search.** The damaged position is not examined | Top-3 hit rate 0.88 for the TM against 0.96-0.97 (one slice) | Reported again; calibration barely changes it. It caps the TM at about 0.88 of the counters' locating, so it does not explain zero repair |
| **C4, the TM ranks candidates badly** | First-step diagnostic: the original is the best candidate in 0.001-0.053 of rows for the TM, 0.040-0.159 for `logreg` | **Confounded.** The best candidate is ranked by scorer term plus damage-model term. The TM's r_sub is at or near its floor on url, ipv6 and time, and only 1e-4 to 4e-4 elsewhere. So substitutions, the main type of DB damage, rarely win for the TM, and the low TM figure is partly C2. Stage 0 also reports the rank by the scorer term alone |

Phase 3's evidence cannot tell C1 from C2, because the damage model is fitted from the scorer's
own terms. Stage 0 separates them cheaply. If the borrowed damage model makes the TM repair but
calibration does not, the cause is C2, and calibration is the wrong fix.

## Prior exposure and what it means for any claim

1. **No unseen data.** url, ipv6, ipv4, date, time and isbn have all been run, in both modes and
   both folds, by every method in this test. Their test-fold results have been read: the variant
   study, Phase 3, and the post hoc diagnostic, which used both folds (DB, single, p = 0.3,
   seed 1).
2. **The hypothesis comes from a test-fold failure.** The calibration idea was formed after the
   Phase 3 test results and that diagnostic had been read.
3. **The frozen temperature already used clean-row information.** kappa 0.5 was chosen on the
   log-loss of clean rows' characters, on the dev folds (VARIANT_STUDY, selection step 1).
4. **In a two-fold cross-fit, nothing is held out from development.** Each fold is the dev fold for
   one choice and the test fold for the other. Cross-fitting stops a choice from being scored on
   the rows it was made on. It does not stop design choices that earlier results informed.
5. This design session read code, documents and stored result files. From the stored records it
   computed one new figure: the mean learned damage rates per scorer and format (DB), quoted in
   the table above. It ran no method and fitted nothing.

**Consequence for claims.** Any result here is **exploratory**. It cannot change the Phase 3 label
(D-057), and it cannot meet the Phase 3 exit. The strongest possible claim is: "on development data
already seen, a TM with label-free calibration repairs at the reference's level; this needs
confirmation on unseen data." A Fail is still informative: it would rule out calibration as the
main cause, under this configuration.

## Reserved formats (dot, ini, lisp, obj): a choice for the owner

These have not been used. As FRESH_FORMAT_STUDY item 6 records, they are not strictly unseen
either: the first 200 characters of one file per format were printed. Their data files were not
opened for this draft. The points below are judged only from the format names and the code.

- **Hard mode only.** None of them has a mutation DB (`formats.MUTATED_FORMATS` lists only the six
  formats used so far). So the primary DB comparison cannot be run on them. In Phase 3 hard mode,
  the reference repaired 0.016 and the floor flag fired at every level. A "Match" there would
  almost certainly be 0 against near 0, which tells us nothing.
- **Code they would need:**
  - loader entries like `variants/fresh.FRESH_SOURCES` (folder and file-name pattern; this needs a
    directory listing);
  - a split assignment (`splits/split_fresh_v1.json` or a new file);
  - a template route: `vartemplate.template_repair` raises an error for unknown formats. By their
    names these are multi-line text or code files. `var_template`'s skeleton (the row's
    non-alphanumeric characters in order) would rarely repeat across files, so it would fall back
    to one forced skeleton. A+T would then flag almost everything and B would rewrite rows;
  - the `FORMATS` assert in `scripts/phase3_run.py`;
  - new TM fits, because no pools are cached. If a whole file is one row, it could be hundreds of
    characters, so the cost is unknown. Position features are clamped at 40.
- **Trade-off.** Using them now spends the project's last untouched data on a test with a floor
  that cannot give an informative answer. Keeping them leaves every claim here exploratory, but
  saves them for a confirmation once a method shows a positive result on development data.
  **Recommendation: keep them reserved** (open decision 1).

## Data

As in Phase 3, unchanged: six formats; modes `db` (primary) and `hard` (secondary); frozen split
`split-v1`; p in {0.1, 0.3, 0.5}; seeds 1-3; levels single, double and triple; folds A and B. That
is 648 datasets, with the same five inner folds grouped by row. Ground truth comes from the DB
`original_text`.

## Scorers and what is frozen

- `cotm` (V1, 2000 clauses, at most 32 literals, T = 400, s = 5, 15 epochs, TM seed 1), `logreg`
  (C = 1), `wb_counter` and `modal` (alpha = 0.1).
- **TM models are not refitted.** The 3,240 cached inner-fold clause pools in
  `results/phase3/pools/` are loaded read-only. The 60-epoch V1 is not used.
- Frozen from Phase 3: features, `N_POS` = 3, `MAX_STEPS` = 4, `T_GRID` {0, 1, 2, 4, 8}, the
  candidate terms, the damage model and its EM (initial rates 0.01), `selection.select`,
  `DEV_DAMAGE_LIMIT` 0.01 and its fallback, `stats.noninferiority` and `stats.damage_bound`.
  **Calibration is the only thing that varies.**

## Calibration methods (label-free, the same for every scorer)

**Notation.** Let `l(c)` be a scorer's frozen log-probability of character c at a position. For
the TM, that is the softmax of the class sums / (0.5 T); for the counters, their own
log-probabilities. A temperature tau gives `P_tau(c) = softmax(l / tau)`. tau = 1 is Phase 3;
tau < 1 makes the scorer sharper (for the TM, kappa = 0.5 tau).

**Fitting data (no labels).** For inner fold k, the calibration is fitted on the rows of the other
four inner folds. Each of those rows is scored by its own out-of-fold model; the five inner-fold
models are assumed similar enough to share one temperature. The targets are the
observed characters of those rows, corrupted ones included. The fit sees no clean text, no
corrupted-row flag, no p, no level and no symbol list. The calibration then applies to fold k's
model.

**Disclosed second-order effect.** The damage model for fold k is fitted on the other folds'
candidate sets, which were built under those folds' calibrations, and those calibrations saw fold
k's rows. This is the same kind of effect as the one disclosed in Phase 3. Likewise, the
models that score the other folds' rows were trained on fold k's (unlabelled) rows.

**Grids (fixed a priori).**
- `TAU_GRID` = {2^(j/4) : j = -14, ..., 8}, from 0.088 to 4 (23 values).
- `EPS_GRID` = {0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3}.

**Methods.**
- **M0, none.** tau = 1. This reproduces Phase 3 and serves as the code check.
- **M1, plain temperature.** The tau in `TAU_GRID` that minimises the mean -log P_tau of the
  observed characters. Ties go to the larger tau.
- **M2, temperature robust to damage.** Choose (tau, eps) from `TAU_GRID` x `EPS_GRID` to maximise
  the sum of log[(1 - eps) P_tau(x) + eps / |alphabet|]. The uniform term soaks up characters that
  no context explains, so tau can fit the bulk of the data. The uniform term uses the dataset's
  observed alphabet and names no symbol. Ties go to the larger tau, then the smaller eps.
  **Only P_tau enters the candidate terms g**; eps is a device for fitting and is not used again,
  since the damage model already accounts for damage.
- **Fixed sharpening, Stage 0 only, never selectable:** tau in {0.5, 0.25}. This is a
  dose-response check of C1. It is not a calibration, and choosing it would be threshold tuning.

The damage model is refitted by the unchanged EM under each calibration, because its inputs (the
terms g) change.

## Pipelines and systems

- **A and A+T**, as in Phase 3, under M1 and M2, for all four scorers. That gives 2 pipelines x
  5 t x 2 methods x 4 scorers = **80 new systems**: 20 TM and 60 counting.
- **B and the template alone** keep their Phase 3 records. B depends only on the top choice, so it
  does not change under any temperature.
- **M0 systems** are Phase 3's own records. The M0 rerun in Stage 0 must reproduce them exactly
  (see "Stage 0").
- **Tie order** (conservative first): template; B by c ascending; A+T by t descending; A by t
  descending; then calibration M0, M1, M2; then scorer name.

## Staged gates (dev only; each stage is recorded before the next runs)

### Stage 0: mechanism check (minutes; dev only; selects nothing)

- **Subset.** DB, single level, p = 0.3, seeds 1-3, six formats. That is 18 datasets per fold,
  and each fold is read on its own.
- **Code check first** (`calib_report.py --code-check`; on failure `results/calib/` is deleted
  before any rerun). M0 runs on the subset for all four scorers and must reproduce the stored
  Phase 3 paths and damage-model parameters exactly. If it does not, fix the code. That is not a
  result.
- **Runs.** Every scorer under M0, M1, M2, tau 0.5 and tau 0.25. In addition, `cotm` under M0, M1
  and M2 with the **borrowed damage model**: theta fitted by the unchanged EM on `logreg`'s
  candidate sets for the same inner folds under the same calibration method (label-free), used
  with the TM's terms g.
- **Reported per fold, for each scorer and variant:**
  - the fitted tau and eps;
  - the mean surprisal at clean and at damaged characters;
  - the top-3 hit rate;
  - the learned rates;
  - the share of rows whose original is the best first-step candidate, ranked both by g + w and
    by g alone;
  - A+T `repair_exact` and damage at each t.

  Labels are used here only to evaluate on the dev subset, as Phase 3's dev tables did.
- **Stop rule S0, per fold f.** Let R0_f be the `repair_exact` of Phase 3's reference
  (`wb_counter|A+T|1`) on fold f's subset. Only runs in which the TM uses its own damage model
  under **M1 or M2** count toward the gate. The borrowed-damage-model and fixed-tau runs are
  reported, but they cannot pass it, because Stage 1 can never select them. Continue only if, on
  both folds, some such TM system in A+T has:
  - subset damage <= 0.01, and
  - `repair_exact` >= R0_f - 0.10. The margin is twice 0.05 because the subset is small and
    nothing has been selected yet.

  Otherwise stop. The outcome is **Fail (Stage 0)**, reported with a reading of the dose-response
  and borrowed-damage-model results:
  - repair only with the borrowed damage model: cause C2;
  - repair only with fixed sharpening: C1 is real, but no label-free calibration finds it;
  - no repair anywhere: neither C1 nor C2 explains it.

### Stage 1: full dev selection (15-45 minutes wall)

- **Runs.** All 648 datasets, four scorers, M1 and M2, A and A+T. Outputs go to `results/calib/`;
  Phase 3 records are reused for M0, B and the template.
- **Selection.** Per dev fold, using `selection.select` as in Phase 3: maximise pooled dev
  `repair_exact` with pooled dev damage <= 0.01; ties follow the order above; the registered
  fallback applies if no system is feasible.
  - TM system: chosen from all `cotm` systems (M0, M1, M2) in the pipelines that pass gate S.
  - Reference: chosen from the 100 non-TM systems (Phase 3's 40 plus the 60 calibrated counting
    systems).
- **Gate S** is recomputed as in Phase 3, against the new reference.
- **Stop rule S1, per fold f, before any cross-fitted number is computed.** The TM system chosen
  on fold f, evaluated on fold f in DB mode, must at the single level have the following (a fold in which no pipeline
  passes gate S has no TM system and also counts as Fail (dev)):
  - `repair_exact` >= R_f - 0.05, and
  - damage <= max(0.01, D_f),

  where R_f and D_f are the reference's on the same records. If either fold fails: **Fail
  (dev)**. Stop, report the dev tables, and compute no cross-fitted comparison. The single level
  is used because that is where Phase 3 failed; double and triple sit at the floor.
- `scripts/calib_report.py --dev-only` reads only in-fold selection metrics (`check_fold`
  guard). Its output and the S1 verdict go into DECISIONS and are committed before Stage 2.

### Stage 2: cross-fitted comparison (seconds; run once)

Run only if S1 passes on both folds and the owner approves it (open decision 4).

## Primary comparison (exactly one, as in Phase 3)

- **TM system:** the dev-selected `cotm` system, cross-fitted.
- **Reference:** the dev-selected best non-TM system from the 100 above, cross-fitted. If the two
  folds choose differently, the records are mixed as in Phase 3.
- **Data:** DB mode, cross-fitted folds, per level. Each level pools the six formats, three rates,
  three seeds and both folds.
- **Statistic:** `repair_exact`, TM minus reference, using the paired bootstrap over originals
  within format (10,000 resamples, seed 1).
  - Non-inferior: one-sided 95% lower bound > -0.05.
  - Superior: the two-sided 95% CI excludes 0.
- **Damage limit:** `stats.damage_bound` on the TM system per level: cluster mean <= 0.02 and
  upper bound <= 0.04.
- **Labels** (every one carries the word "exploratory"):

| Label | Condition |
|---|---|
| Fail (Stage 0) | S0 stopped the test |
| Fail (dev) | S1 stopped the test |
| Fail (damage) | damage fails at any level |
| Fail (inferior) | damage passes; non-inferiority fails at any level |
| Match | damage and non-inferiority pass at all three levels; not Superior |
| Superior | damage passes and superiority holds at all three levels |

- **Floor flag** as in Phase 3: a level where the reference is below 0.05 is marked
  uninformative.
- **H1 answer (secondary label):** "repairs" if the TM system's pooled DB `repair_exact` is
  >= 0.05 with damage passing at every level; otherwise "does not repair".

**Secondary results (descriptive):**
- hard mode, with the same systems;
- the TM against `logreg` and `wb_counter` under the same calibration and pipeline;
- the learned rates per calibration;
- the fitted tau and eps per format;
- the Stage 0 tables.

## Stop rules after the run

- Each stage runs once on frozen code. A crashed task is rerun unchanged.
- No grid, method, limit, threshold or scorer setting changes after any Stage 0 number is seen.
- After any Fail: report it and stop. A further repair attempt needs a new pre-registration and
  owner approval.
- A pass does not reopen Phase 3. Phase 4 is not started on the strength of this test.

## Compute (20 processes; from Phase 3's measured timings)

- **No TM fit.** All pools are cached: 3,240 files, 196 MB.
- **Repair stage measured in Phase 3** (PHASE3_TABLES, cost): `cotm` 2.2-6.1 CPU-s per dataset;
  counters 0.9-3.1 CPU-s per dataset, including their refit.
  - Fitting a calibration is a grid search over at most 184 settings, on about 1,000-3,000
    characters per inner fold. It should take well under 1 s.
  - Sharper scorers keep more rows active for more steps, so allow 3 times the measured time.
- **Stage 0:** 36 datasets x 4 scorers x 5 variants, plus 3 borrowed-damage-model runs. That is
  about 830 tasks x up to 10 s, about 2.3 CPU-h at most, **about 10 minutes wall**.
- **Stage 1:** 648 datasets x 4 scorers x 2 methods = 5,184 tasks x up to 10 s, about 14 CPU-h at
  most, **about 45 minutes wall at most** (about 15 minutes at the measured rate).
- **Reports:** a few minutes each (bootstrap).
- **Total: under 1.5 wall-hours, worst case.** The gates exist for integrity, not to save
  compute.

## Code changes (before any run)

1. **`src/datarepair/variants/calibration.py` (new).**
   - `TAU_GRID`, `EPS_GRID`;
   - `fit_m1(logp, observed)` and `fit_m2(logp, observed, n_classes)`, returning tau (and eps);
   - `apply(logp, tau)`, a log-softmax of logp / tau;
   - `head_with(head, tau)`, which wraps a `scorers.heads` entry.
2. **`scripts/phase3_run.py`:** an option `--calib {M0,M1,M2,T0.5,T0.25}` and
   `--channel-from logreg` (Stage 0 only), plus `--pools` read-only and `--out results/calib`.
   - Per dataset: build the five inner-fold scorers, score all rows out of fold, fit the
     calibration for fold k on the other folds' rows, then candidates, EM and A paths, as before.
   - Store tau and eps per inner fold.
   - With M0, paths, first-step candidates and damage-model parameters equal Phase 3's records
     (timing fields aside).
3. **`scripts/calib_report.py` (new),** reusing the functions of `phase3_report.py`:
   - `--stage0`;
   - `--dev-only`, which reads in-fold metrics only;
   - the full report.
4. **`tests/test_calibration.py` (new):**
   - M0 reproduces the Phase 3 candidate terms and paths on a synthetic set;
   - the calibration and EM outputs do not change when the clean rows are shuffled;
   - **equivariance:** renaming characters leaves edits unchanged up to the renaming;
   - the top choice b* is the same for every tau;
   - M2's tau is never larger than M1's on synthetic rows, and strictly smaller on a constructed
     case with heavy injection of random characters;
   - no row's calibration was fitted on its own inner fold;
   - selection never reads cross-fitted records in `--dev-only` (`check_fold`);
   - the dev report's pass and fail paths (Phase 3's labels are tested in `test_phase3.py`);
   - existing tests are unchanged.

## Open decisions for the owner (at most four)

1. **Spend the reserved formats as an unseen test?** **Recommendation: no.** They are hard-mode
   only, where every method sits at the floor, so a Match would not be informative. They also
   need new loaders, templates and TM fits. Keep them for confirming a positive development
   result.
2. **Which calibrations may be selected?** **Recommendation: M1 and M2 (label-free), chosen
   between on dev like t; fixed sharpening as a Stage 0 diagnostic only.** Making fixed tau
   selectable would raise the chance of H1. But that is tuning with dev labels, not calibration,
   and it adds selection effects.
3. **The reference pool.** **Recommendation: Phase 3's 40 systems plus the 60 calibrated counting
   systems** ("same treatment"). The bar can only rise. Keeping Phase 3's frozen reference
   (`wb_counter|A+T|1`) would make the test easier, but it would not compare like with like.
4. **Run Stage 2 automatically if S1 passes?** **Recommendation: no.** Stop after Stage 1, report
   to the owner, and run Stage 2 only on approval, labelled exploratory. It takes seconds, and a
   human check before the only cross-fitted number costs little.

## Not covered

- TM refits, other epochs, other clause counts, and TM-seed variance.
- Pipeline B, which calibration cannot change.
- Unseen formats (see open decision 1).
- Real-world data.

## Deviations

1. 2026-12-13, after the freeze, before any calibrated run: `calib_report.load` raised `KeyError`
   on Phase 3 records (no `calib` field), a bug from the last review fix. Fixed and tested; report
   code only, no record changed.
