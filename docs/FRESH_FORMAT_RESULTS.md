# Fresh-format test of the coalesced TM: results

**Outcome: Fail** (pre-registered rule, run once on 2026-12-13). The TM at 60 epochs has lower
masked-character log-loss than the best comparator (logistic regression) on json_small and higher
log-loss on tinyc. A *worse* verdict on any eligible format is a Fail. The goal "the TM must beat
counting" (D-050) is not met
for V1 at 60 epochs on json_small and tinyc, with the same local features for every scorer. No re-run, further setting or repair stage follows (stop rule).

| format | TM minus logreg, nats per character [95% CI] | verdict |
|---|---|---|
| json_small | -0.102 [-0.186, -0.029] | better |
| tinyc | +0.075 [+0.024, +0.125] | worse |

Pre-registration: `docs/FRESH_FORMAT_STUDY.md`, frozen in commit 2347344.

## Gate G0 and comparator selection (recorded before any TM task)

Records: `results/fresh/g1_counters.jsonl` (216 tasks, not tracked), SHA-256
`fd26f96c73a2c8aa97d93e72c99e23c969187fbaf8ef9e9ba2a088b87cba2e80`.

Both formats are eligible. Note: on json_small, dev fold A, `logreg` selects C = 10, the edge of
its registered grid; the grid is not changed.

### Comparator selection (per format and dev fold)

| format | dev fold | scorer | config | dev log-loss |
|---|---|---|---|---|
| json_small | A | modal | alpha0.1 | 1.5841 |
| json_small | A | wb_counter | default | 1.0804 |
| json_small | A | logreg (best) | C10 | 0.6429 |
| json_small | B | modal | alpha0.1 | 1.5508 |
| json_small | B | wb_counter | default | 1.0705 |
| json_small | B | logreg (best) | C1 | 0.6301 |
| tinyc | A | modal | alpha0.1 | 2.8414 |
| tinyc | A | wb_counter | default | 1.8834 |
| tinyc | A | logreg (best) | C1 | 1.0938 |
| tinyc | B | modal | alpha0.1 | 2.6439 |
| tinyc | B | wb_counter | default | 1.6497 |
| tinyc | B | logreg (best) | C1 | 1.0856 |

### G0: context gain (best context comparator minus modal, test log-loss)

| format | context comparator (A, B) | difference [95% CI] | eligible |
|---|---|---|---|
| json_small | logreg, logreg | -0.882 [-1.020, -0.749] n=98 | yes |
| tinyc | logreg, logreg | -1.619 [-1.723, -1.514] n=98 | yes |

## Verdict and secondary tables (`scripts/fresh_report.py`, headings demoted only)

### G1: TM (seeds 1, 2, 3) minus best comparator

| format | kappa head (A, B) | difference [95% CI] | verdict | 97.5% CI |
|---|---|---|---|---|
| json_small | softmax_k0.5, softmax_k0.5 | -0.102 [-0.186, -0.029] n=98 | better | -0.102 [-0.199, -0.021] n=98 |
| tinyc | softmax_k0.5, softmax_k0.5 | +0.075 [+0.024, +0.125] n=98 | worse | +0.075 [+0.017, +0.132] n=98 |

**Outcome: Fail**

### Secondary (descriptive)

Pooled log-loss, TM minus best: -0.013 [-0.062, +0.031] n=196

| format | scorer | log-loss | top-1 | ECE | TM minus scorer [95% CI] |
|---|---|---|---|---|---|
| json_small | cotm_e60 | 0.6453 | 0.8377 | 0.051 | - |
| json_small | modal | 1.6289 | 0.5678 | 0.072 | -0.984 [-1.091, -0.887] n=98 |
| json_small | wb_counter | 1.1842 | 0.7648 | 0.052 | -0.539 [-0.749, -0.350] n=98 |
| json_small | logreg | 0.7470 | 0.8411 | 0.041 | -0.102 [-0.186, -0.029] n=98 |
| tinyc | cotm_e60 | 1.2314 | 0.7205 | 0.027 | - |
| tinyc | modal | 2.7748 | 0.3362 | 0.046 | -1.543 [-1.658, -1.428] n=98 |
| tinyc | wb_counter | 1.9431 | 0.6141 | 0.062 | -0.712 [-0.860, -0.566] n=98 |
| tinyc | logreg | 1.1559 | 0.7253 | 0.038 | +0.075 [+0.024, +0.125] n=98 |

### By character type (TM minus best, log-loss)

| format | digit | letter | other |
|---|---|---|---|
| json_small | +0.147 [+0.023, +0.264] n=80 | -0.411 [-0.636, -0.205] n=88 | +0.002 [-0.007, +0.011] n=98 |
| tinyc | +0.461 [+0.376, +0.551] n=96 | +0.016 [-0.124, +0.125] n=98 | +0.063 [+0.015, +0.125] n=98 |

### Per TM seed (cannot change the outcome; kappa chosen on the pooled seeds)

| format | TM seed | log-loss | TM minus best [95% CI] |
|---|---|---|---|
| json_small | 1 | 0.6469 | -0.100 [-0.187, -0.026] n=98 |
| json_small | 2 | 0.6490 | -0.098 [-0.182, -0.025] n=98 |
| json_small | 3 | 0.6400 | -0.107 [-0.189, -0.035] n=98 |
| tinyc | 1 | 1.2299 | +0.074 [+0.025, +0.122] n=98 |
| tinyc | 2 | 1.2289 | +0.073 [+0.021, +0.124] n=98 |
| tinyc | 3 | 1.2354 | +0.079 [+0.026, +0.131] n=98 |

### Cost (fit seconds per dataset, 5 inner folds)

| format | scorer | config | fit s | model size |
|---|---|---|---|---|
| json_small | cotm_e60 | clauses2000_epochs60_maxlit32 | 282.4 | 24884 |
| json_small | logreg | C0.1 | 8.2 | - |
| json_small | logreg | C1 | 1.1 | - |
| json_small | logreg | C10 | 1.6 | - |
| json_small | modal | alpha0.1 | 0.0 | - |
| json_small | modal | alpha1 | 0.0 | - |
| json_small | wb_counter | default | 0.1 | - |
| tinyc | cotm_e60 | clauses2000_epochs60_maxlit32 | 1336.4 | 39372 |
| tinyc | logreg | C0.1 | 4.4 | - |
| tinyc | logreg | C1 | 5.1 | - |
| tinyc | logreg | C10 | 5.3 | - |
| tinyc | modal | alpha0.1 | 0.2 | - |
| tinyc | modal | alpha1 | 0.2 | - |
| tinyc | wb_counter | default | 0.3 | - |

## Reading the tables

- The TM has lower log-loss than `modal` and `wb_counter` on both formats (secondary,
  descriptive). Against `logreg`, part of the registered bar, it is better on json_small and worse
  on tinyc.
- The per-format intervals also exclude 0 at 97.5%. The pre-registration uses that level only
  after an Inconclusive outcome, so it licenses no json_small superiority claim here.
- The three TM seeds agree in sign and similar size. This shows the result does not hinge on the
  TM seed; it says nothing about data sampling.
- The risk stated in advance (a json_small loss from overfitting) did not occur; the loss came on
  tinyc, the larger format.
- Pooled over the two formats the difference is -0.013 [-0.062, +0.031], a tie produced by one win
  and one loss. Pooled is descriptive and has no veto.
- Top-1 accuracy of the TM is slightly below `logreg` on both formats (no CI reported). ECE is
  higher on json_small (0.051 against 0.041) and lower on tinyc (0.027 against 0.038).
- By character type (descriptive, uncorrected) the TM is worse on digits in both formats
  (json_small +0.147, tinyc +0.461). It is better on json_small letters (-0.411), level on tinyc
  letters and json_small other characters, and worse on tinyc other characters (+0.063).

## Two post-hoc observations (neither changes the outcome)

Computed after the outcome from the stored records, not produced by `fresh_report.py`, and
without confidence intervals. Per-character figures weigh long and often-scored originals more
than the registered per-original statistic does, so the two are not comparable.

**json_small, the comparator's setting.** The two folds chose different `logreg` settings (A:
C = 10, B: C = 1), and cross-fitting scores each fold with the other's choice. Per character this
gives 0.668 overall, against about 0.649 for C = 1 on both folds and 0.655 for C = 10 on both.
The TM scores 0.602. Fixing C = 1 with hindsight shrinks the TM's per-character lead from about
0.066 to about 0.047. The TM was not given a matching hindsight choice of temperature, so this is
not a like-for-like comparison.

**tinyc, by scored fold.** Per original, TM against `logreg` is 1.279 against 1.149 on fold A and
1.184 against 1.163 on fold B. Per character, fold B is level (1.081 against 1.086). With two
folds this cannot be told apart from sampling noise.

## Deviations and records

No deviation from the pre-registration after the freeze. TM seeds 1-3 were run sequentially on 20
processes; the 8-hour fallback did not apply. No task was re-run.

| file (in `results/fresh/`, not tracked) | SHA-256 |
|---|---|
| g1_tm_seed1.jsonl | `272b5348999434992e40fb7d43daee57094e066a1b00633d2382e538ce5c54b5` |
| g1_tm_seed2.jsonl | `fa1ee906d06c75cdc8c750cf394190b665ee8204cece3e22653282750e689d8c` |
| g1_tm_seed3.jsonl | `6ac7c4e0db0c252e78e3cdb5b0b6ac3952ff39a2c05130eaba103c73f38a0b64` |
| report_g1.md | `5c41342161d20b3c5d4ba396bc43922087195ada7f43cdda17cfcfd28ed51d01` |
