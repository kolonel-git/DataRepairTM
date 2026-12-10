# Held-out split design

Status: **approved by the user 2026-12-10 (D-036), including per-level pooling of the damage
bound.** Produced by a read-only design review
(DECISIONS P-6, D-035) and checked by the implementing session where marked *(verified)*. Implemented
2026-12-10 (D-039): `splits.py`, `splits/split_v1.json`, `selection.py`, `stats.py`, per-row
records in `metrics.py`, `runner.py --folds`.

## Problem

No hyperparameter may be chosen on rows that are later scored. Every dataset of a format is built
from the same 100 originals, with one mutant per original per level. Seeds only choose which
originals are corrupted. Splitting by seed, level or rate therefore leaks:

- at p = 0.3 the five seeds cover only about 82 distinct mutants;
- for date, time and isbn the DB rows are index-aligned across levels *(verified)*, so a seed
  corrupts the same originals at every level;
- corrupted sets are nested across rates for a fixed seed in 4 of 5 seeds; seed 5 has one
  exception *(verified; the review said "nested" without the exception)*.

The unit of evidence is the distinct original (or mutant), not the run.

## Recommended protocol: 2-fold swap cross-fitting over originals

1. **Freeze the split before any TM run.** Per format, order distinct originals by
   `sha256("split-v1|" + text)` and assign them to folds A and B, balancing row counts and keeping
   duplicates together. Commit the assignment file. Do not draw it with `random.Random(1..5)`,
   because `sample` has a prefix property and would reproduce a seed's corrupted set.
   Result: date, time, isbn 50/50; url (70 unique originals, some duplicated) 54/46 rows.
2. **Build datasets within a fold.** Fold f, level L, rate p, seed s: the fold's rows only, with
   `round(p * n_f)` mutants (5 / 15 / 25 at n = 50), canonical row order by hash. `make_dataset`
   stays unchanged so Phase 1 remains reproducible.
3. **Run every configuration on both folds** (TM, and any tuned baseline), saving per-row outcomes.
4. **Pre-register the selection rule.** One configuration per dev fold, shared across formats,
   levels and rates (the method cannot know p or the level). Example: maximise pooled dev
   `repair_exact` subject to pooled dev damage <= 0.01; ties go to the smaller model. Grid of at
   most about 50 configurations.
5. **Cross-fit.** Configuration chosen on A is scored on B and vice versa. A guard asserts that no
   test-fold original reaches the selection code.
6. **Paired comparison.** Baselines are re-run on the same fold datasets. Primary comparator:
   `shape_template` with its a-priori parameters. If the TM is tuned, the tunable baselines are
   tuned the same way and reported as a secondary comparator.
7. **Statistics clustered by original.** Phase 3: per level, pool formats and rates, average each
   mutant over its appearances, one-sided 95% paired bootstrap (resampling originals within
   format), compare the lower bound with -0.05. Damage: same pooling, cluster-bootstrap upper
   bound plus a Clopper-Pearson check at the original level.
8. **Report** the dev-test gap and whether the two folds chose the same configuration.
9. **Later phases** reuse the same frozen split. Hard-mode mutants stay in their original's fold.
   ipv4 and ipv6 stay unexamined until Phase 5 so they can serve as a confirmatory test.

Every original is scored exactly once, so test power stays close to the full-data level.

## Options compared

| Option | Leakage | Test power | Notes |
|---|---|---|---|
| Single 50/50 dev/test split | none if split by original | halved (about 144 distinct mutants per level, pooled) | simple |
| **2-fold swap cross-fitting (recommended)** | none at the original level | about unchanged (288 per level, pooled) | configurations may differ by fold; report it |
| Fit on all 100 rows, select on dev rows | test rows are inputs to tuning fits | unchanged | breaks the no-tuning-on-scored-rows rule; sensitivity analysis at most |
| Separate dev format | none | loses a whole format | transfer doubtful (isbn has little structure); useful as a secondary check |
| Confirm on unexamined formats (ipv4, ipv6) | lowest | n/a | later confirmatory test (Phase 5) |

## Numbers

Distinct test mutants with five seeds, pooled over the three fixed-width formats: 120 (p = 0.1),
252 (p = 0.3), 288 (all rates), per level. Outcomes are almost fixed by the mutant (within-mutant
variance 0.007-0.027 against 0.10-0.24 between mutants, measured on `shape_template`), so the
sample size is the number of distinct mutants.

Phase 3 non-inferiority power (true difference 0, margin 0.05, one-sided 0.05), at n = 288: 0.98
if the variance of the paired difference is 0.05, 0.85 at 0.10, 0.71 at 0.15. The TM's real
variance is unknown; a TM that behaves like the template should be at the favourable end.

**Damage bound (approved: <= 0.02 with upper 95% bound <= 0.04).** Worst case, Clopper-Pearson
one-sided upper bounds *(verified)*: 0 damaged of 50 gives 0.058 (fails); 0 of 100 gives 0.030;
1 of 150 gives 0.031; 6 of 300 gives 0.039 (passes); 7 of 300 gives 0.043 (fails).
**Consequence:** the bound can only be met when pooled over formats (and rates) per level, with
all 300 originals. Per format it is effectively unattainable. The ROADMAP wording has to state this
pooling unit (needs user approval: it refines an approved criterion).

## Required code changes (P-13 and new items)

1. `splits.py`: frozen hash-ordered fold assignment, committed file, tests for stability,
   grouping of duplicates, balance, and independence from `random.Random(1..5)`.
2. `data.py`: `Dataset` gains original ids and fold; new `make_fold_dataset`.
3. `runner.py`: fold protocol, configuration dimension, per-row `rows.csv`; aggregates derived
   from it; regression test that the per-row path reproduces the current `summary.csv`.
4. `metrics.py`: scoring from per-row records or with a row mask (pooled micro-F1).
5. Selection module that refuses test-fold originals and applies the pre-registered rule.
6. Statistics module: paired cluster bootstrap and Clopper-Pearson.

## Disclosures for the write-up

- There is no untouched test set for date, time or isbn: every original and DB mutant was examined
  in Phase 1 (threshold sweep, probes, review diagnostics). Only ipv4, ipv6 and hard-mode mutants
  generated after the design is frozen are fresh.
- Seeds, levels and rates share originals; standard deviations over seeds understate uncertainty.
- Test datasets have 50 rows, Phase 1 tables 100 rows. Phase 1 numbers become a descriptive
  reference only, shown next to the fold-dataset numbers.
- The cross-fitted estimate describes the selection procedure, not one fixed configuration.
- Whether baselines were tuned symmetrically, and which comparator a non-inferiority claim used.
- The damage bound is pooled per level, not per format.

## Not verified

The TM's real paired variance; whether configurations tuned at n = 50 transfer to n = 100; the
damage proxy covers only `masked_lr` at threshold 0.005, p = 0.3; coverage of the cluster bootstrap
with few damaged originals (not simulated); whether the Phase 3 test should pool rates (assumed).
