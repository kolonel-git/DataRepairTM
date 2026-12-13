# Fresh-format test of the coalesced TM: pre-registration

Status: **pre-registration, 2026-12-13; run approved by the owner (D-051); no method has been run
on these formats.** The
commit that adds the code, tests and frozen split listed under "Code changes" is the time stamp. Anything changed after a result is seen is listed under "Deviations"
with the reason. Directive: owner, 2026-12-13: the goal "the Tsetlin Machine must beat counting"
governs this test (it settles, for this test only, the D-033 / D-046 conflict in favour of
superiority).

## Question

Does V1, the coalesced TM of `docs/VARIANT_STUDY.md` in its selected configuration (2000 clauses,
at most 32 included literals, T = 400, s = 5, focused negative sampling, weighted clauses) trained
for **60 epochs instead of 15**, achieve lower masked exact-character log-loss than the best
counting comparator on two context-rich formats never used in this project? There is no repair
stage.

## Prior exposure (disclosed before any result)

1. **60 epochs is post hoc.** It was chosen after the variant study's exploratory run (deviation 9),
   where V1 at 60 epochs beat `logreg` on url (-0.092 [-0.155, -0.049], seed-1 datasets) and lost
   on date, time and isbn. The formats below were chosen because they look context-rich, the
   condition under which that run favoured the TM. A pass speaks to such formats only.
2. **Main session (2026-12-13):** read about 4 rows of each format and their length statistics
   (json_small: 100 unique, single-line, length 10-14; tinyc: 100 unique, one row contains a
   newline, length 10-115, median 55).
3. **Design session (2026-12-13):** listed the file names; computed, without printing any row,
   aggregate statistics: no non-ASCII byte, no `\r`, no tab, no trailing newline, no
   leading or trailing whitespace; exactly one tinyc row with an internal `\n`; alphabet size
   (json_small 34: 10 digits, 16 lower-case, 0 upper-case, 8 other; tinyc 47: 10, 26, 0, 11);
   fraction of non-alphanumeric characters (0.683, 0.534) and of spaces (0.013, 0.173); total
   characters (1228, 4525); non-alphanumeric characters per row (json_small 5-10, tinyc 5-88,
   median 28; 84 tinyc rows have more than 10); longest alphanumeric run (5 in both); tinyc
   characters beyond position 40 (1138 of 4525; none in json_small).
4. **Old results broken down for design (dev formats only):** computed on 2026-12-13 from the
   stored 60-epoch records of the variant study, and not previously reported: log-loss per
   softmax temperature and format (below), paired per-original standard deviations against
   `logreg`, and per-format fit times. Only the selected-head summary had been seen before.
5. The artifact contains `tools/gen_tiny_json_corpus.py`, which suggests json_small is generated
   by a grammar. The file was not opened.
6. dot, ini, lisp and obj (`original_files/`) stay reserved. They are not unseen: while listing
   the folders in the main session (2026-12-13), the first 200 characters of one file from each
   were printed. No statistic was computed and no method was run on them. An earlier draft of this
   item said they had not been examined.
7. **Pre-run code review (2026-12-13):** an Opus review of the implementation read
   `splits/split_fresh_v1.json`, which shows about 50 json_small originals.
8. **Mutants equal to another original** (string comparison only, no method): json_small 1 at
   single and 1 at triple, none at double; tinyc none. They are left as generated.

## Data

- **Formats.** `json_small` (`original_files/json_small_data/NNNN_small.json`) and `tinyc`
  (`original_files/tinyc_data/original_N.c`), 100 files each, one original per file.
- **Loading.** Each file is one original: `read_bytes().decode("utf-8")`, no stripping, no line
  splitting. Index = the integer in the file name, ascending (numeric, not lexicographic order:
  `original_10.c` precedes `original_100.c` lexicographically). The 0-based position in this order
  is the original's index. Ground truth is the file content; there is no artifact DB for these
  formats, so the CLAUDE.md rule "ground truth from the DB `original_text`" does not apply.
- **Multi-line row.** The tinyc row with an internal newline is kept unchanged. `\n` is an
  ordinary character of class "other" for the features, the hard-mode generator and every scorer.
  Records are written as JSON, which escapes it. Nothing in the pipeline splits on lines.
- **Split.** `splits/split_v1.json` is not changed. A new file `splits/split_fresh_v1.json` holds
  the assignment of the two new formats, computed by the unchanged `splits.compute_split` (order by
  `sha256("split-v1|" + text)`, greedy balance). All originals are distinct, so each fold has 50.
  The file is written and committed before any method runs on these formats.
- **Corruption.** Hard mode only (no DB mutants exist), with the frozen generator
  `variants/hardmode.py`: `mutate(original, fmt, level, index, alphabet)` unchanged, key
  `hard-v1|json_small|level|index` and `hard-v1|tinyc|level|index`. Alphabet: the sorted set of
  characters of all 100 originals of the format, the same rule as `hard_pairs`. This is the data
  generator, not a method input; methods see only their dataset's rows. Because `\n` and space are
  in the tinyc alphabet as "other" characters, substitution and insertion can place them in any
  row.
- **Datasets.** Construction of `variants/datasets.make_dataset` (canonical order by split hash,
  `random.Random(seed).sample` over the fold): p = 0.3, levels single/double/triple, seeds 1-3,
  folds A and B: 2 formats x 3 levels x 3 seeds x 2 folds = **36 datasets**, each 50 rows with 15
  mutants. p and the levels are kept from the variant study for comparability. Scores are on clean
  rows only, so corruption acts only as training contamination; the nine datasets per fold give
  each original about six clean scorings under different training sets, which reduces
  training-set noise in its cluster value. Expected scored originals per format: about 97 (an
  original corrupted under all three seeds, probability 0.027, is never scored).

## Task, features and scorers (unchanged)

Masked exact-character prediction, features and the 5-fold row-grouped inner cross-fitting are
those of `docs/VARIANT_STUDY.md` (`variants/features.py`, `scripts/variant_run.py::run_g1`).

- **Clamps kept frozen.** Position clamp 40 and field clamp 10, fields split on non-alphanumerics.
  On these formats they saturate: 25% of tinyc characters share the clamped start position, 84 of
  100 tinyc rows exceed 10 delimiters, json_small is 68% delimiters with fields of at most 5
  characters. Changing the features would make the TM no longer V1 and would be a choice made after
  seeing these statistics. The saturation is shared by every scorer, and the +-2 character window
  means no scorer sees long-range structure (bracket nesting, quote state). The test is therefore
  "TM against counting on the same local features", not "TM on full program context".
- **Comparators:** `modal` (alpha in {0.1, 1}), `wb_counter` (none), `logreg` (C in
  {0.1, 1, 10}). Logistic regression stays in the bar.
- **TM:** `cotm_e60` (`clauses2000_epochs60_maxlit32_seed1`; `--tm-seed` changes the suffix,
  which the report strips to pool seeds), probability head softmax of class sums / (kappa x T).
  The Helin head is not a candidate.

## Selection (cross-fitted, per format)

All selection uses dev-fold log-loss on clean characters of one format, pooled over levels and
seeds; the choice made on fold A is scored on fold B and vice versa. No test-fold row enters
selection.

1. **Comparator configurations:** `modal` alpha and `logreg` C per (format, dev fold).
2. **Best comparator:** per (format, dev fold), the comparator with the lowest dev log-loss at its
   selected configuration. Fold A's and fold B's best may differ; the reference record set is then
   the mixture, as in `variant_report.py g1`.
3. **TM temperature kappa** per (format, dev fold), from **{0.05, 0.1, 0.25, 0.5, 1, 2, 4}**, on the
   dev log-loss pooled over TM seeds 1-3. The stored value (0.5) is not used: it was chosen at 15
   epochs, pooled over fixed-width formats. At 60 epochs the optimum is format-dependent
   (log-loss over the old grid, all folds, seed-1 datasets, computed 2026-12-13: url 0.540 / 0.274 /
   0.128 / 0.191 / 0.982 for kappa 0.05 / 0.1 / 0.25 / 0.5 / 1; date, time and isbn best at 1, the
   grid edge). Dev selection treats kappa exactly as C and alpha are treated. The grid is extended
   by 2 and 4 because the edge was binding in three of four old formats; the extra heads are
   post-hoc computations on the same stored class sums.

Selection is per format, not pooled over formats as in the variant study, because the pass rule
is per format and the 60-epoch temperature differs by format. It is applied identically to the
TM and the comparators.

## TM seeds

TM seeds 1, 2, 3, all on all 36 datasets. **Primary statistic: the TM's per-original log-loss
averaged over the three seeds** (cluster pooling of the three seeds' records; each seed scores the
same rows, so this is the plain mean; it is not an ensemble of probabilities). Per-seed results are
reported and cannot change the verdict. Each TM seed is a separate, sequential invocation
(`--tm-seed`), seed 1 first, so no seed is left partial. Compute fallback, declared now: if after
the first 20 completed seed-1 tasks the projected wall time exceeds 8 hours, seeds 2-3 are dropped, the primary
becomes seed 1, and this is reported.

## Gates and outcomes

All CIs: 95% two-sided paired bootstrap over distinct originals (`analysis.bootstrap_ci`, 5000
resamples, seed 1, cluster = per-character log-loss of one original pooled over its clean
appearances; each original weighs equally regardless of length).

- **G0 (feasibility, per format; run and recorded before any TM task starts).** Context gain =
  best context comparator minus `modal`, cross-fitted test log-loss, where the context comparator
  is the one of {`wb_counter`, `logreg`} with the lower dev log-loss per (format, dev fold), and
  `modal` is at its dev-selected alpha. A format is **eligible** if the CI upper bound is below 0.
  The variant study's registered wb-minus-modal contrast is not reused, because Witten-Bell was
  shown to be overconfident on sparse contexts at this sample size (VARIANT_RESULTS, G0 note);
  dev selection between the two context comparators avoids that bias without looking at test rows.
- **G1 (primary, per eligible format).** D_f = TM minus best comparator, mean per-character
  log-loss. Per-format verdict: *better* if the CI upper bound < 0, *worse* if the lower bound > 0,
  *tie* otherwise.
- **Outcome (one label, fixed now):**

| Outcome | Condition | Meaning |
|---|---|---|
| Not testable | no format eligible | context does not help here; no TM task is run |
| **Pass** | every eligible format *better* | V1 at 60 epochs beats the best comparator on fresh context-rich formats |
| Fail | any eligible format *worse* | V1 does not beat counting; mixed results count as fail |
| Inconclusive | otherwise (no *worse*, not all *better*) | not shown; the goal is not met |

- **Multiple comparisons.** Pass requires every eligible format to pass at 95% (an
  intersection-union test), so no correction is needed for the pass claim. Fail is declared on
  either of two formats, so its false-fail rate under a true tie on both is at most about 5%
  (2 x 2.5%). A format-specific superiority statement after an Inconclusive outcome requires its
  97.5% CI (Bonferroni over two formats) to exclude 0.
- **Secondary, descriptive, no veto:** pooled over eligible formats (stratified bootstrap); top-1
  accuracy; TM against each comparator; by character type (digit, letter, other); ECE (15 bins);
  per-TM-seed table; cost. A pooled win can come from one format (the variant study's V1-vs-modal
  gain came entirely from url), which is why pooled is not primary.
- **Stop rule.** Whatever the outcome, no re-run with other epochs, clamps, kappa grids, seeds or
  formats, and no repair stage is added to this test. Inconclusive does not license more data on
  these formats. Any follow-up needs a new pre-registration and owner approval; dot, ini, lisp and
  obj stay reserved for it.

## Power

Paired per-original standard deviation of 60-epoch V1 minus `logreg`, hard mode, seed-1 datasets
(computed 2026-12-13 from stored records): url 0.27, date 0.19, time 0.29, isbn 0.31. With about
97 originals, SE is about 0.028 and the CI half-width about 0.055; 80% power needs a true effect
of about 0.08 nats per character. The url effect at 60 epochs (-0.092) would be detected with
about 90% power if the standard deviation transfers. Averaging over TM seeds and about six clean scorings per original
should reduce it somewhat; json_small's 10-14 character rows make each cluster a mean of few
characters and will raise it. Effects below about 0.05 nats are expected to end Inconclusive.

**Risk stated in advance.** json_small datasets hold about 600 characters (about 490 per inner
training fold), the size at which 60-epoch V1 overfitted the fixed-width formats (+0.2 to +0.5
nats against `logreg`). A *worse* verdict on json_small, and hence Fail, is a plausible outcome.

## Compute

Measured 60-epoch fit time per dataset, five inner folds (variant study, 20 concurrent
processes; scoring adds under 1%): date 264 s
(1000 characters per format), time 237 s (800), isbn 404 s (1300), url 1066 s (3238, alphabet 47);
the mean, 493 s, is close to 4 x 134 s. Scaled by characters: tinyc (4525, alphabet 47) about
1500 s, json_small (1228, alphabet 34) about 400 s per dataset. Per TM seed: 18 x 1500 + 18 x 400
= about 34,000 CPU-s (9.5 CPU-hours); three seeds about 29 CPU-hours, about 1.5-2 wall-hours on 20
processes, bounded by the tinyc tail (about 25 minutes per task). Comparators: 216 tasks, minutes.

## Order of work

1. Commit this file, the code, tests and `splits/split_fresh_v1.json`; tests pass. The report
   script is tested on synthetic records only.
2. Run the comparators (36 datasets x 6 configurations) to `results/fresh/g1_counters.jsonl`.
   Write G0 and the comparator selection; commit them. Seeing the comparator results licenses no
   change to the TM protocol.
3. If no format is eligible: stop (Not testable). Otherwise run `cotm_e60`, TM seeds 1-3, on the
   eligible formats only.
4. Run `scripts/fresh_report.py` once; record the outcome in `docs/FRESH_FORMAT_RESULTS.md` and
   DECISIONS. A crashed task is re-run unchanged (the TM is seeded); nothing else is re-run.

## Code changes (before any run)

1. `src/datarepair/variants/fresh.py` (new):
   - `FRESH_FORMATS = ("json_small", "tinyc")`, directory and file-name pattern per format.
   - `load_originals(fmt) -> list[str]`: numeric file order, bytes decoded as UTF-8, no stripping;
     asserts 100 files with indices 1-100.
   - `FRESH_SPLIT_FILE`, `compute_fresh_split()` (calls `splits.compute_split`),
     `write_fresh_split()`, `load_fresh_split()` (verifies the file against a fresh computation,
     as `splits.load_split` does).
   - `hard_pairs_from(fmt, level) -> tuple[tuple[str, str], ...]`: alphabet = sorted set over the
     100 originals; `hardmode.mutate(o, fmt, level, i, alphabet)` with i the 0-based numeric
     position. `hardmode.py` itself is not edited.
   - `FRESH_FORMATS` is **not** added to `formats.MUTATED_FORMATS` (that would change
     `splits.compute_all` and break the `split_v1.json` check).
2. `src/datarepair/variants/datasets.py`: `pairs("hard", fmt, ...)` dispatches to
   `fresh.hard_pairs_from` for fresh formats; `pairs("db", fresh_fmt, ...)` raises `ValueError`
   (otherwise `sqlite3.connect` would silently create an empty DB file); `make_dataset` takes the
   assignment from `load_fresh_split()` for fresh formats, `load_split()` otherwise. Construction
   otherwise unchanged.
3. `src/datarepair/variants/scorers.py`: `KAPPAS = (0.05, 0.1, 0.25, 0.5, 1.0)`,
   `FRESH_KAPPAS = KAPPAS + (2.0, 4.0)`; `heads(kind, T, kappas=KAPPAS)`. Default output unchanged.
4. `scripts/variant_run.py`: `run_g1` passes `kappas=FRESH_KAPPAS` when `t["fmt"]` is a fresh
   format; `--formats json_small tinyc --modes hard` then runs the stage with no other change.
   TM seeds 2-3 via the existing `--tm-seed`.
5. `scripts/fresh_report.py` (new): per-(format, fold) selection (comparator configurations, best
   comparator, kappa over softmax heads only, Helin excluded, TM configurations relabelled without
   the seed so the three seeds pool); G0 table and eligibility; per-format G1 CIs and the outcome
   label; the secondary tables. Uses `analysis.cluster`, `bootstrap_ci`, `paired`.
6. `tests/test_fresh.py` (new):
   - loader: 100 distinct originals per format; numeric order (`original_2.c` at index 1); no
     stripping; exactly one tinyc original contains `\n` and it survives loading;
   - split: 50/50 per format, stable on recomputation; `load_split()` still passes and the bytes
     of `split_v1.json` are unchanged;
   - hard mode: deterministic; every mutant differs from its original and uses only the format's
     alphabet; `hard_pairs("date", lv)` unchanged (regression);
   - datasets: fold rows disjoint and from the fold's originals only; `pairs("db", "tinyc", ...)`
     raises; `make_dataset` for a dev format unchanged (regression);
   - heads: default names unchanged; fresh heads add `softmax_k2`, `softmax_k4`;
   - report, on synthetic records: selection never reads test-fold records; outcome labels for
     all-better (Pass), one worse (Fail), better plus tie (Inconclusive), no eligible format (Not
     testable); seed pooling equals the mean of per-seed cluster values.

## Not covered by this test

- Repair, the goals' first metric: a Pass shows a better scorer, not better repair.
- Long-range context beyond the +-2 window and the clamps.
- Whether the formats are representative of real data (json_small is probably generated).

## Deviations

None yet. Each entry will be written before the result it affects.
