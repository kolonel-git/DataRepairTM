# Phase 2 results: Tsetlin Machine detector (grid of 2026-12-10)

> **Reading revised (2026-12-11, D-046).** Two independent reviews found the selected TM
> reproduces a per-position modal-class counter on 13,500 of 13,500 rows, so these results show
> no learning beyond counting. "Gate met" is passed by the shortcut probes; "readable rules"
> restate a lookup table; theta <= 0 and the round count are inert. Phase 2 is closed as a
> negative result; the follow-up is the variant study (`docs/VARIANT_STUDY.md`).

Protocol: docs/SPLIT_DESIGN.md (2-fold cross-fitting over originals), TM design docs/TM_DESIGN.md,
selection rule D-043, analysis D-044 (fixed before results). 48 configurations x 270 fold datasets
= 12,960 runs, 270 minutes on 20 processes. Raw output `results/tm_grid/` (gitignored); reproduce
with `scripts/tm_grid.py` then `scripts/tm_report.py`. Every number below was produced by those
scripts and checked by a second query *(verified)*; interpretation is marked *(reading)*.

## Headline
- **date and time: gate met in all 18 cells (F1 1.000, no false alarms).** The TM's row flags
  are identical to `probe_symbol_or_length` on every row *(verified)*. *(reading)* The TM
  reproduced the template detector; this is not evidence that it learned more than "odd symbol
  or wrong length".
- **isbn: gate failed in 6 of 9 cells** (p = 0.1: F1 0.699; p = 0.3: 0.904; p = 0.5: 0.951,
  passes). Recall is 1.000; all 303 false alarms are valid rows ending in `X` *(verified)*. The
  failure was declared in advance for p = 0.1; it also reaches p = 0.3. `shape_template` fails
  p = 0.1 (0.909) for the same reason but passes p = 0.3 (0.964-0.997).
- **Readable rules: 269 of 270 test datasets pass** both thresholds (agreement and reproduction
  >= 0.95). k = 4 or 8 in 254 datasets; about 53 rules of 7 literals per model.
- **No self-vouching:** out-of-fold and final-model flags agree on 100% of rows in every test
  dataset. Recomputed clause sums equal TMU's exactly in every run.
- **The settings barely matter.** 42 of 48 configurations produce identical flags on all 270
  datasets; the other 6 (100 clauses, T 50, s 5) differ on 2 isbn datasets only *(verified)*.

## Selection
No configuration met the dev false-alarm limit (0.01) on either fold, because every configuration
flags the `X` rows (fold A has 2 such originals, fold B 7). The pre-registered fallback applied
(lowest false-alarm rate, then fewest clauses, then name) and chose `c40_T20_s3_th-0.25_r2` on
both folds. *(reading)* Since 42 configurations tie exactly, the choice is immaterial; the
dev-test gap (F1 0.982 vs 0.947) reflects the different `X` counts of the folds, not overfitting.

## Detection table (cross-fitted test folds, pooled over both folds and five seeds)

| fmt | level | rate | TM F1 | TM min | gate | false alarms | shape_template F1 | symbol_or_length F1 | position_support F1 | agree SoL | agree PS |
|---|---|---|---|---|---|---|---|---|---|---|---|
| date | double | 0.1 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.746 | 1.000 | 0.932 |
| date | double | 0.3 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.898 | 1.000 | 0.932 |
| date | double | 0.5 | 1.000 | 1.000 | pass | 0.0000 | 0.975 | 1.000 | 0.932 | 1.000 | 0.928 |
| date | single | 0.1 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.769 | 1.000 | 0.940 |
| date | single | 0.3 | 1.000 | 1.000 | pass | 0.0000 | 0.980 | 1.000 | 0.866 | 1.000 | 0.918 |
| date | single | 0.5 | 1.000 | 1.000 | pass | 0.0000 | 0.982 | 1.000 | 0.867 | 1.000 | 0.876 |
| date | triple | 0.1 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.746 | 1.000 | 0.932 |
| date | triple | 0.3 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.872 | 1.000 | 0.912 |
| date | triple | 0.5 | 1.000 | 1.000 | pass | 0.0000 | 0.996 | 1.000 | 0.903 | 1.000 | 0.894 |
| isbn | double | 0.1 | 0.699 | 0.588 | FAIL | 0.0956 | 0.909 | 1.000 | 0.709 | 0.914 | 0.832 |
| isbn | double | 0.3 | 0.904 | 0.833 | FAIL | 0.0914 | 0.990 | 1.000 | 0.801 | 0.936 | 0.800 |
| isbn | double | 0.5 | 0.951 | 0.909 | pass | 0.1040 | 0.986 | 1.000 | 0.834 | 0.948 | 0.784 |
| isbn | single | 0.1 | 0.699 | 0.588 | FAIL | 0.0956 | 0.909 | 1.000 | 0.774 | 0.914 | 0.858 |
| isbn | single | 0.3 | 0.904 | 0.833 | FAIL | 0.0914 | 0.964 | 1.000 | 0.857 | 0.936 | 0.852 |
| isbn | single | 0.5 | 0.951 | 0.909 | pass | 0.1040 | 0.955 | 1.000 | 0.812 | 0.948 | 0.784 |
| isbn | triple | 0.1 | 0.699 | 0.588 | FAIL | 0.0956 | 0.909 | 1.000 | 0.699 | 0.914 | 0.828 |
| isbn | triple | 0.3 | 0.904 | 0.833 | FAIL | 0.0914 | 0.997 | 1.000 | 0.781 | 0.936 | 0.788 |
| isbn | triple | 0.5 | 0.951 | 0.909 | pass | 0.1040 | 0.998 | 1.000 | 0.820 | 0.948 | 0.764 |
| time | double | 0.1 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.952 | 1.000 | 0.990 |
| time | double | 0.3 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.962 | 1.000 | 0.976 |
| time | double | 0.5 | 1.000 | 1.000 | pass | 0.0000 | 0.996 | 1.000 | 0.922 | 1.000 | 0.916 |
| time | single | 0.1 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.920 | 1.000 | 0.984 |
| time | single | 0.3 | 1.000 | 1.000 | pass | 0.0000 | 0.990 | 1.000 | 0.887 | 1.000 | 0.936 |
| time | single | 0.5 | 1.000 | 1.000 | pass | 0.0000 | 0.973 | 1.000 | 0.824 | 1.000 | 0.846 |
| time | triple | 0.1 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.917 | 1.000 | 0.982 |
| time | triple | 0.3 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.946 | 1.000 | 0.966 |
| time | triple | 0.5 | 1.000 | 1.000 | pass | 0.0000 | 1.000 | 1.000 | 0.909 | 1.000 | 0.900 |

Cells passing the F1 gate: 21 of 27.

"TM min" is the worst single dataset in the cell. "agree SoL/PS" is the share of rows where the
TM's flag equals `probe_symbol_or_length` / `probe_position_support`.

## Consequences for Phase 3 *(reading)*
- Clean-row false-alarm rate is 0 for date and time and about 10% for isbn. If Phase 3 repairs
  every flagged row, the `X` rows become damage. Pooled per level over the three formats this is
  about 3% damage, above the 2% limit, so the Phase 3 exit would fail on this alone unless
  flagged `X` rows are left unchanged by the repair step or the detector stops flagging them.
- The `X` problem therefore stops being an optimisation-stage item if Phase 3 is to pass.

## Limitations
- Results describe the selection procedure on DB corruption, where symbols and length give the
  answer away; hard mode (Phase 4) is the real test of format learning.
- All date, time and isbn data was examined in Phase 1 and the `X` effect was known before the
  grid (SPLIT_DESIGN, TM_DESIGN disclosures).
- Rule rendering is valid but not yet readable as a format description (D-042).
