# Analysis plan for the v6 experiments (frozen 2026-10-20, amended 2026-10-27)

**Status.** Written and frozen on 2026-10-20, amended on 2026-10-27 after an independent council review (see the amendment log). Both dates are **before any TM run on v6**.

**What the freeze does and does not guarantee.** The plan was frozen *after* the five baselines had been run on v6 and their CV, test and repeated-split scores had been seen, and the v6 test set had already been scored once (2026-09-30). The class framing (JavaScript and TypeScript merged) was decided after seeing the per-language baseline scores. So this is **not a pre-registration in the strict sense**: it is a plan frozen after the baselines and before the Tsetlin Machine (TM) results, with every earlier look disclosed. What it does fix in advance: the TM settings, the way the main TM setting is chosen, the equivalence test and its margin, the targets and their pass/fail rules, the fallbacks, and the data-efficiency study (section 10).

From now on, any change goes into the amendment log at the bottom with the date, the reason, and whether it was made before or after seeing a result. Plain-language background: [concepts.md](concepts.md) (analysis plan, equivalence test, ambiguity ceiling, learning curve, statistical power, spike). What "finished" means for the project: [roadmap.md](roadmap.md), *Definition of done for v1.0*.

Two items are code completed after the freeze but **before any TM run on v6**: the exact-refetch command (section 1) and the class-merge option (section 2, done in PR #14). Neither can change a result by itself, and both are checked against the hashes below.

## Why a plan
So far many choices were made after looking at results (epoch rule, a verdict rule, thresholds, collection settings; all logged in [issues-and-fixes.md](issues-and-fixes.md) and [PROGRESS.md](../PROGRESS.md)). Each was reasonable, but together they make the results hard to trust as research: with enough small choices, a good-looking number can appear by chance. Writing the choices down before the TM results exist, and sticking to them, removes that doubt as far as possible.

## 1. Data
- Dataset v6 as described in [dataset-card-v6.md](dataset-card-v6.md): `data/processed-v6/`, SHA-256 prefixes train `80a71a412bc8`, test `a20567d1250d`, hard `60b3f50662ef`, folds `5c7b8ed4a599`. Any rebuild that changes a hash is a new dataset version and is handled by the rules below.
- **Reproducibility gate (amended 2026-10-27).** Every snippet in `data/processed-v6/` keeps repo, commit, path and line range, and the collection manifests keep the commit of every repo, so an exact refetch is possible in principle. It can fail if a repo was deleted, made private or rewritten. The steps, in order:
  1. **Spike:** refetch 20 random snippets (seeded) by repo, commit, path and lines and compare the text with the local copy. Any mismatch is understood before the full command is built.
  2. **`collect from-manifest`:** refetch everything and compare each snippet with the local copy; success means the four hashes above are reproduced.
  3. **Tolerance rule:** if some repos cannot be refetched, the dataset becomes **v6.1** = v6 without the snippets of the unavailable repos (a repo's train/test side does not change: the split hashes the repo name). The new hashes go into the dataset card and the amendment log **before any TM run**; the baselines are rerun on v6.1 and the v6 baseline numbers are marked superseded.
  4. **Fallback:** if more than **5%** of the snippets are unavailable (threshold proposed by the assistant, to be confirmed by the maintainer), the local v6 files stay the frozen snapshot, reproducibility is reported as partial, and the manifest plus a verification script are the released artifact.
  5. **Redistribution:** the released artifact is the manifest and the verification script, never the code text. MIT, Apache-2.0 and BSD licenses require the copyright notice to travel with copies; refetching from upstream avoids copying. `data/` stays gitignored.
- **Test set status (amended 2026-10-27).** The v6 test set is **not untouched**: the baselines scored it on 2026-09-30. Consequences, fixed now: (a) no choice may use test or repeated-split scores (features, TM settings, epochs, smallest model, margin all use CV on train only, as before); (b) the repeated splits (section 6) and CV are the primary evidence, because they test many repo-level resplits instead of one set; (c) the single-test-set score of every model is reported as descriptive, with a bootstrap interval, and described as "scored before" for the baselines; (d) the clean outside check is the wild set planned after v1.0.

## 2. Classes and views
- **Primary: 13 classes.** JavaScript and TypeScript are merged into one class `js_ts` for training and scoring (decided 2026-10-20; class name chosen by the maintainer). C and C++ stay separate classes.
  - **Reason, stated openly:** the label is the file extension, and about a third of TypeScript windows contain no TypeScript syntax, so no model can separate those from JavaScript (the ambiguity ceiling). The decision was taken **after** seeing the v6 baseline results on this pair (JavaScript 0.70, TypeScript 0.75 F1); it is a change of the task definition, not a tuning step, and it is recorded as such.
  - Implemented: `merge: js_ts` in the configs and `--merge js_ts`, recorded in every report and model file; folds and test repos are unchanged (PR #14).
- **Secondary, always reported in the same table as the primary** (amended 2026-10-27: not a footnote):
  - the original 8 languages (`--languages core`, same folds), for comparison with v5; not affected by the merge;
  - the 14-class score (JavaScript and TypeScript separate), so the cost of the merge stays visible;
  - the per-pair confusion and an approximate ambiguity ceiling for JavaScript/TypeScript and C/C++.
- The README and the report show the 13-class headline, the original-8 score and the 14-class score side by side.

## 3. Targets and pass/fail rules (amended 2026-10-27)
Each target has one sentence that says what counts as a pass. A miss is reported as a miss.
- **Accuracy, original 8 languages:** pass if the TM's mean macro-F1 over the 10 repeated splits (original-8 view) is **>= 0.96**; CV and the single test score are shown beside it.
- **Accuracy, 13 classes:** pass if the equivalence verdict of the TM against the best baseline (section 6) is **equivalent** or **better**. *Inconclusive* and *worse* are not a pass and are reported as such, with the interval.
- **Size:** pass if the **official model file** (JSON, format `codelangtm.tm/1`) is **< 500 KB**. The compiled C size and a bit-packed size are reported beside it but do not decide the target. The real size at 400 and 800 clauses is measured in the spikes (roadmap step 3); the earlier numbers (about 270 KB and 530 KB) were extrapolations from v5.
- **Speed:** pass if the **median** end-to-end time per snippet (binarize + predict, one snippet at a time) of the **C runtime** is **< 0.1 ms** on the maintainer's machine; the 95th percentile and the Python time are reported beside it.

## 4. Features (CV only)
- Rerun the ablation config (`configs/ablations.yaml`, all studies) on v6 train with `--merge js_ts`, models logistic regression and Naive Bayes.
- **Selection rule, fixed now:** for each setting take the mean CV macro-F1 of the two models. Among settings whose paired difference to the best setting is within one fold standard deviation of that difference, choose the one with the smallest M, then the fewest n-gram sizes, then delimiters off. That setting is frozen for every v6 model (baselines and TM).
- Slice result for reference (not used for the choice): class-balanced M=1000 was +0.008 +/- 0.009 over M=500, M=2000 no better.

## 5. TM settings and training (CV only; amended 2026-10-27)
The amendment replaces "full protocol at 400 and 800 clauses" with a cheaper two-stage design that answers the same question.
1. **Clause sweep first (CV only):** 50, 100, 200, 400 and 800 clauses per class (T=100, s=5, weighted clauses), **3 seeds** (1-3), epochs per setting from `tm-curve` with the existing rule (`epoch_rule: max`, 11-epoch smoothed held-out curve, up to 150 epochs). The sweep needs no test data.
2. **Main setting rule:** the main TM setting is the **smallest setting whose mean CV macro-F1 is within 0.010 of the best setting's** (the margin of section 6) **and whose official model file is under 500 KB**. If the smallest qualifying setting is not unique by size, take the one with the fewer clauses. This is a rule, not a choice after seeing the results.
3. **Full protocol on the main setting only:** CV, one fit on all of train scored once on test, and 10 repeated splits (more if section 6 says so), **5 seeds** (1-5), exactly as in v5 (`tm-results`). The official model is the median-CV seed (`tm-select`).
- **Compute:** the earlier estimate (1-2 h per setting) is not measured. Before the sweep starts, one fold of one setting is timed and the schedule is written to PROGRESS.
- Spike runs that train a model only to measure its file size (roadmap step 3) must not look at test scores; `tm-train` gets a `--no-test` flag for this.

## 6. Primary comparison (amended 2026-10-27)
- **Question:** is the main TM setting equivalent to the best baseline on v6?
- **Best baseline:** the baseline with the highest CV macro-F1 on v6 with the frozen features (expected: logistic regression; chosen by the rule, not by name). Naive Bayes is reported as a second comparison.
- **Primary measure:** macro-F1 on the **10 repeated repo-level splits** (paired with the baseline on the same splits). **The 5-fold CV view has 4 degrees of freedom and cannot show equivalence at this margin** (in v5 its interval was about +/- 0.04), so CV is reported as a descriptive second view only, never as the equivalence evidence.
- **Test:** equivalence test (two one-sided tests, TOST) on the per-split differences with the Nadeau-Bengio corrected variance, as already used. **Margin (decided): +/- 0.010 macro-F1** (one point). Verdict: *equivalent* if the 90% interval lies inside +/- margin; *worse* if it lies entirely below -margin; *better* if entirely above +margin; otherwise *inconclusive*.
- **Power check before any TM run:** from the v6 baselines' 10 repeated splits, compute the standard deviation of the per-split difference between two baselines (logistic regression minus Naive Bayes) and the half-width the 90% interval would have with the planned corrected variance. If that half-width is above 0.010, the number of repeated splits rises from 10 to 20 (and then 30) before the TM runs. This changes only the number of repeats, is decided before any TM result, and is recorded in the amendment log. v5's interval (869 snippets) does not carry over to v6 (8,993 snippets).
- **Uncertainty on the single test set:** bootstrap over test repositories (1,000 resamples, whole repos resampled within each language) for macro-F1 and each language's F1.
- **Multiple comparisons:** the primary family is {TM vs best baseline on the 13 classes, TM vs best baseline on the original 8}; Holm correction across it. Everything else is descriptive.
- **The same margin of one point is used everywhere** in the project: this test, the main setting (section 5) and the "enough data" point of the data-efficiency study (section 10).
- **Result templates, written before the result exists.** The README states the headline from the verdict, with the measured numbers:
  - *equivalent:* "On the 13 classes the TM is equivalent to the best baseline within one F1 point (difference X, 90% interval [a, b])."
  - *better:* "The TM scores X points higher than the best baseline (90% interval [a, b])."
  - *inconclusive:* "The TM is not shown to differ from the best baseline, and not shown to be equivalent either: the difference is X, 90% interval [a, b], wider than the one-point margin."
  - *worse:* "The TM trails the best baseline by X points (90% interval [a, b]); the case for the TM rests on readability, size and speed."
  A non-pass is a legitimate result. It does not stop v1.0.

## 7. Secondary analyses (descriptive)
- Per-language F1 and confusion matrices; the 14-class and pair views (section 2). **A per-pair table** (confusion counts and F1 for C/C++ and for JavaScript/TypeScript in the 14-class view) is shown next to the 13-class macro-F1, because an average over 13 classes can hide the weak pairs; the weakest class's F1 is reported for every model.
- Hard examples: scored only on the 41 from test repos; HTML reported with and without the hard-example policy.
- Error analysis out of fold (`codelangtm errors`) on v6 train. The HTML-in-JavaScript probe needs a `javascript` class and is skipped in the merged view (issues-and-fixes M13).
- **Short snippets: stretch item (amended 2026-10-27, was in v1.0):** cut 1-, 3-, 5- and 10-line windows from the v6 *test* repos (no new collection) and report F1 by length for every model. The cutting rule (seeded, from the same files as the test windows, no overlap with training repos) is fixed when the code is written, before any result. Done only if the stop date allows (section 11).
- **After v1.0:** the external baseline (Guesslang; it needs an old TensorFlow, probably a separate environment) and the wild test set (the clean outside check).

## 8. Interpretability measures (in v1.0, decided; amended 2026-10-27)
Defined now and measured for the TM, for logistic regression **and for Naive Bayes** (all three can be inspected, so the claim is "a clause is more readable than a weight", not "the others are black boxes") on the same test windows:
- **Explanation size:** the number of clauses (TM) or features (logistic regression, Naive Bayes) needed to account for 90% of the winning language's vote margin over the runner-up.
- **Rule length:** literals per clause that fired, and per explanation.
- **Faithfulness check:** removing the explanation's features flips or keeps the prediction (share of flips).
- **Early spike (roadmap step 3):** a small version (50 test windows of v5, the official v5 model against logistic regression) runs before the expensive steps, because it decides whether the readability claim has any support. If the TM's explanations are not smaller or shorter, the README says so and the claim changes.
- **Limit, stated in the README:** these are proxies. No person has been asked whether the clauses are easier to read. A small reader check (classmates read 10 explanations each) is planned after v1.0.

## 9. Not allowed after freezing
Changing features, settings, epoch rule, margin, primary measure or the class framing because of a v6 TM result. If something has to change (a bug, a broken assumption), it goes into the amendment log, and the report shows both the planned and the amended result. The 2026-10-27 amendments were all made before any TM result existed.

## 10. Data-efficiency study (after v1.0, milestone M8; specified here in advance)
Recorded now so the later study is not tuned to its results. Details may be refined before it starts, with an amendment-log entry.
- **Question:** how little training data does each model need, how fast does it train, and when do the TM's clauses and signatures settle?
- **Design:** learning curve. Train on 1, 2, 4, 8, 16, 32, 64 and all (112) training repos per language, sampling whole repos; the vocabulary is selected again from each subset; every size is scored on the same held-out CV folds; several random draws x 5 folds x 3 seeds per size. TM settings fixed at the main v1.0 setting. Models: TM, Naive Bayes, logistic regression. Classes: the 13 and the original 8.
- **Measures per size:** macro-F1 (overall and per language), fit time and epochs until the TM levels off, and for the TM clause statistics (precision, empty clauses, rule length, model size) and signature agreement with the full-data models.
- **"Enough data" point (n\*):** the smallest size whose CV macro-F1 is within **0.010** of the same model's full-data score and stays within it at every larger size.
- **Signatures formed:** the smallest size at which the subset model's signature n-grams agree with the full-data models as much as two full-data seeds agree with each other.
- **Data efficiency:** the TM's n\* against each baseline's, and F1 at small budgets (10 and 50 snippets per language).
- The test set is scored once at the end; every choice is on CV.

## 11. Delivery rules (added 2026-10-27)
- **Hard stop date.** v1.0.0 is tagged on the stop date with whatever is finished. Date: **not set yet; the maintainer writes it here before roadmap step 4 starts.**
- **Order of work:** the spikes first (roadmap step 3), then the reproducibility gate, then baselines, the sweep, the full protocol, the interpretability measures and the C runtime. The **web demo and the short-snippet evaluation are stretch items**: they are done only if the stop date allows, and v1.0.0 is tagged without them otherwise.
- **C runtime equality:** the C runtime must produce the **same class sums (integers) and the same predicted class as the Python model on every snippet of the test set**, not only the same accuracy. A mismatch is a bug until proven otherwise.
- **README glossary:** the README explains clause, window, macro-F1, equivalence test (TOST) and the corrected t-test in one line each.

## Amendment log
| Date | Change | Reason | Before or after seeing a result |
| --- | --- | --- | --- |
| 2026-10-20 | JavaScript and TypeScript merged into one class for the primary 13-class analysis (section 2) | Label is the file extension and about a third of TypeScript windows carry no TypeScript syntax; no model can separate them | After seeing v6 baseline results on this pair (not after any TM result); 14-class score still reported |
| 2026-10-27 | Status text: "frozen after the baselines, disclosed" instead of pre-registered; v6 test set declared not untouched; CV and repeated splits are the primary evidence (sections 1, 6) | Council review: the freeze came after the baselines and the merge decision | Before any TM run |
| 2026-10-27 | Reproducibility gate with spike, tolerance rule (v6.1), 5% fallback and manifest-only release (section 1) | Council review: v6 cannot be rebuilt from search; licensing | Before any TM run |
| 2026-10-27 | Merged class is called `js_ts` (was written `javascript_typescript`); 14-class and original-8 scores shown in the same table (section 2) | Maintainer's naming choice; council review | Before any TM run |
| 2026-10-27 | One pass/fail sentence per target; size is the official JSON model file; speed is the C runtime median (section 3) | Council review: targets were fuzzy between 8 and 13 classes | Before any TM run |
| 2026-10-27 | Clause sweep first (3 seeds, CV only), main setting = smallest within 0.010 of the best and under 500 KB, full 5-seed protocol on that setting only (section 5); `tm-train --no-test` | Council review: cut compute and scope; the 530 KB figure was an extrapolation | Before any TM run |
| 2026-10-27 | CV is descriptive only for equivalence; power check can raise the repeats from 10 to 20/30; result templates for all four verdicts (section 6) | Council review: 4 degrees of freedom cannot show equivalence; no fallback wording for a null result | Before any TM run |
| 2026-10-27 | Per-pair table next to the 13-class average (section 7) | Council review: an average can hide the weak pairs | Before any TM run |
| 2026-10-27 | Short-snippet evaluation moved from v1.0 to a stretch item; Guesslang and the wild set stay after v1.0 (section 7) | Council review: scope too large for one maintainer | Before any TM run |
| 2026-10-27 | Interpretability: Naive Bayes added as a third subject; early spike on v5; limit "proxies, no reader study" stated (section 8) | Council review: the readability claim was measured last and only against logistic regression | Before any TM run |
| 2026-10-27 | Delivery rules: hard stop date, step order, stretch items, C runtime equality on class sums, README glossary (section 11) | Council review | Before any TM run |
