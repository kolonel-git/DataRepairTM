# TM variant study: results (2026-12-11)

Protocol: `docs/VARIANT_STUDY.md` (pre-registered before any variant was trained; deviations
1-8 listed there, each written before the result it affects). Raw output in `results/variants/`
(gitignored); tables regenerated with `scripts/variant_report.py {g1,g2,confirm,seeds}`.
Every number below comes from those tables. Labels: *(measured)* = read from a table;
*(reading)* = interpretation.

## Headline

1. **No variant beats counting-style comparators on masked prediction.** The best TM (V1,
   coalesced) is worse than logistic regression on the same features: pooled log-loss
   +0.083 nats [+0.068, +0.096], top-1 -0.003 [-0.007, +0.001] *(measured)*. It beats the
   position-only counter on url (-1.92 nats) and the Witten-Bell counter everywhere, but loses
   to the position-only counter on time and isbn (+0.14) *(measured)*.
2. **V2 (Helin probabilities) changes calibration, not knowledge.** Same top-1 as V1; log-loss
   worse (+0.104 vs logreg); ECE 0.115 vs 0.113 *(measured)*.
3. **V3 (convolutional) is the weakest learner.** +0.583 nats vs logreg, top-1 -0.085; on url
   0.59 top-1 against 0.97 for V1 *(measured)*.
4. **V4 (Graph TM) did not learn at the registered training budget.** Top-1 0.09-0.18 (the
   position-only counter reaches 0.30-0.57); +1.33 nats vs logreg *(measured, seed-1 datasets)*.
   The encoding is sound: with 60 instead of 15 epochs its training top-1 on one dataset rises
   from 0.33 to 0.52-0.54 and delimiters go from 0% to 96-100% *(measured, in-sample,
   exploratory)*. It is also 3-4x slower than V1 per dataset on a GPU.
5. **Repair:** the registered repair stage failed for every method, and its one pre-declared
   revision failed its sanity gate. Repair numbers are descriptive only. Under the revised
   search, V1 repairs as often as `logreg` and `wb_counter` (0.022 vs 0.019 and 0.037 exact,
   damage 0.005-0.007); `shape_template` remains far ahead on fixed width (date db 0.41)
   *(measured)*.
6. **Feasibility (G0):** on the fixed-width formats context features add little or nothing
   beyond position; on url they matter a great deal *(measured; see G0)*. The fixed-width data is
   grammar-generated with near-uniform digits, so "beat counting" is close to impossible there by
   construction *(reading)*.

## Setup in one paragraph

Each method sees only the rows of one fold dataset (50 rows, 30% corrupted; date, time, isbn,
url; DB corruption and a new symbol-free hard mode; levels single/double/triple; seeds 1-3; folds
A/B = 144 datasets). Every character is predicted from its context with the character itself
masked, by a model trained on the other four-fifths of the rows; scores are computed on clean
rows only. Configurations and probability heads are chosen on one fold and scored on the other.
Paired 95% CIs come from a bootstrap over distinct originals within format and mode.

## G0: does context help a counter?

Registered test, Witten-Bell back-off counter minus position-only counter (log-loss; negative =
context helps) *(measured)*:

| format | db | hard |
|---|---|---|
| date | +0.327 [+0.249, +0.405] | +0.334 [+0.256, +0.412] |
| time | +0.690 [+0.567, +0.811] | +0.696 [+0.578, +0.813] |
| isbn | +0.571 [+0.505, +0.633] | +0.576 [+0.510, +0.637] |
| url | -1.854 [-1.970, -1.724] | -1.818 [-1.938, -1.689] |

Supplementary (not registered): logistic regression on the same features minus position-only:
date -0.09, time +0.03, isbn +0.14 to +0.15, url -2.06 to -2.11. *(reading)* Witten-Bell is
overconfident on sparse six-feature contexts with about 40 training rows, so its fixed-width
loss is partly an estimator effect. Logistic regression shows the honest picture: a small gain
on date, none on time and isbn, a large gain on url.

## G1: masked prediction (primary evidence)

Mean per-character log-loss / top-1 on clean characters, cross-fitted *(measured)*:

| scorer | date db | date hard | time db | time hard | isbn db | isbn hard | url db | url hard |
|---|---|---|---|---|---|---|---|---|
| modal (= Phase 2 TM, exact chars) | 1.292 / 0.568 | 1.267 / 0.558 | 1.648 / 0.381 | 1.614 / 0.382 | 2.012 / 0.300 | 1.970 / 0.300 | 2.365 / 0.320 | 2.308 / 0.322 |
| wb_counter | 1.620 / 0.587 | 1.601 / 0.591 | 2.338 / 0.375 | 2.310 / 0.373 | 2.583 / 0.296 | 2.546 / 0.295 | 0.511 / 0.908 | 0.490 / 0.912 |
| logreg | 1.202 / 0.597 | 1.181 / 0.592 | 1.678 / 0.383 | 1.650 / 0.383 | 2.147 / 0.301 | 2.124 / 0.303 | 0.254 / 0.977 | 0.249 / 0.977 |
| V1 cotm | 1.312 / 0.586 | 1.229 / 0.587 | 1.833 / 0.379 | 1.716 / 0.378 | 2.175 / 0.308 | 2.097 / 0.308 | 0.431 / 0.971 | 0.408 / 0.971 |
| V2 cotm + Helin | 1.392 / 0.586 | 1.316 / 0.587 | 1.776 / 0.379 | 1.603 / 0.378 | 2.260 / 0.308 | 2.174 / 0.308 | 0.413 / 0.971 | 0.417 / 0.971 |
| V3 ctm | 1.558 / 0.556 | 1.448 / 0.569 | 2.055 / 0.377 | 2.042 / 0.368 | 2.527 / 0.301 | 2.521 / 0.299 | 1.825 / 0.594 | 1.736 / 0.597 |
| V4 gtm (seed 1 only) | 2.450 / 0.141 | 2.309 / 0.142 | 2.528 / 0.129 | 2.363 / 0.184 | 2.761 / 0.120 | 2.665 / 0.101 | 3.473 / 0.087 | 3.443 / 0.088 |

Each TM minus each comparator, log-loss, both modes pooled (negative = TM better)
*(measured)*:

| TM | vs | date | time | isbn | url | pooled |
|---|---|---|---|---|---|---|
| V1 | modal | -0.009 [-0.036, +0.020] | +0.143 [+0.118, +0.168] | +0.145 [+0.124, +0.168] | -1.917 [-2.006, -1.826] | -0.289 [-0.310, -0.269] |
| V1 | wb_counter | -0.340 [-0.395, -0.282] | -0.549 [-0.631, -0.471] | -0.428 [-0.474, -0.384] | -0.081 [-0.152, -0.018] | -0.371 [-0.402, -0.340] |
| V1 | logreg | +0.079 [+0.064, +0.096] | +0.111 [+0.090, +0.130] | +0.001 [-0.026, +0.026] | +0.168 [+0.108, +0.211] | +0.083 [+0.068, +0.096] |
| V2 | modal | +0.075 [+0.029, +0.124] | +0.058 [+0.033, +0.084] | +0.226 [+0.188, +0.265] | -1.922 [-2.059, -1.760] | -0.268 [-0.300, -0.232] |
| V2 | wb_counter | -0.256 [-0.322, -0.189] | -0.635 [-0.717, -0.552] | -0.348 [-0.401, -0.294] | -0.086 [-0.179, +0.018] | -0.351 [-0.386, -0.314] |
| V2 | logreg | +0.163 [+0.122, +0.205] | +0.025 [-0.003, +0.053] | +0.081 [+0.042, +0.121] | +0.163 [+0.121, +0.222] | +0.104 [+0.084, +0.125] |
| V3 | modal | +0.223 [+0.176, +0.269] | +0.417 [+0.356, +0.480] | +0.533 [+0.467, +0.601] | -0.556 [-0.618, -0.496] | +0.211 [+0.181, +0.242] |
| V3 | wb_counter | -0.108 [-0.181, -0.032] | -0.276 [-0.363, -0.185] | -0.040 [-0.117, +0.034] | +1.280 [+1.203, +1.346] | +0.129 [+0.089, +0.169] |
| V3 | logreg | +0.312 [+0.265, +0.356] | +0.384 [+0.328, +0.443] | +0.389 [+0.316, +0.460] | +1.529 [+1.433, +1.610] | +0.583 [+0.550, +0.616] |
| V4 | modal | +1.088 [+1.046, +1.131] | +0.839 [+0.799, +0.877] | +0.721 [+0.684, +0.761] | +1.122 [+1.012, +1.232] | +0.931 [+0.903, +0.960] |
| V4 | wb_counter | +0.774 [+0.692, +0.855] | +0.125 [+0.016, +0.227] | +0.155 [+0.087, +0.227] | +2.951 [+2.828, +3.057] | +0.875 [+0.826, +0.920] |
| V4 | logreg | +1.172 [+1.128, +1.216] | +0.808 [+0.756, +0.860] | +0.608 [+0.550, +0.668] | +3.178 [+3.039, +3.277] | +1.329 [+1.292, +1.361] |

V4 rows are paired with the comparators on V4's seed-1 datasets only (deviation 5).

**G1 gate (superiority over the best counting comparator, which was `logreg` on both dev
folds):** failed by V1, V2 and V3 on every format and mode except one cell (V2, time hard,
-0.047 [-0.081, -0.013]), which is one of eight cells and not supported by top-1 *(measured)*.
By character type, V1 is worse than logreg on digits (+0.099) and delimiters (+0.050); on
letters (url only) it is -0.103 [-0.328, +0.090], inconclusive *(measured)*.

Calibration (ECE, 15 bins): modal 0.064, wb_counter 0.073, logreg 0.096, V1 0.113, V2 0.115,
V3 0.080, V4 0.133 *(measured)*. Selected configurations (same on both dev folds): V1 2000
clauses, at most 32 literals, softmax kappa 0.5; V2 same models, Helin head; V3 2000 clauses,
window 5, kappa 0.5; V4 500 clauses, depth 1, kappa 1.

**TM-seed variance (V1 selected configuration, all 144 datasets)** *(measured)*:

| TM seed | log-loss (softmax) | top-1 | minus logreg, softmax | minus logreg, Helin (V2) |
|---|---|---|---|---|
| 1 | 1.479 | 0.528 | +0.083 [+0.068, +0.096] | +0.104 [+0.084, +0.125] |
| 2 | 1.470 | 0.530 | +0.075 [+0.060, +0.088] | +0.091 [+0.072, +0.111] |
| 3 | 1.481 | 0.526 | +0.086 [+0.071, +0.099] | +0.106 [+0.086, +0.127] |

The gap to logreg is stable across TM seeds; the conclusion does not depend on seed 1.

## G2: repair (descriptive; the repair stage failed)

- **Registered search:** no abstention margin met damage <= 0.01 for any comparator; test
  `repair_exact` 0.000 (logreg) to 0.018 (wb_counter). Not run for TMs (deviation 7).
- **Revised search** (deviation 7) failed its declared sanity gate on dev. Run unchanged for every
  scorer; cross-fitted test results, pooled over formats, modes and levels *(measured)*:

| scorer | repair_exact | damage | detect F1 | row accuracy |
|---|---|---|---|---|
| do nothing (reference) | 0 | 0 | 0 | 0.700 |
| modal | 0.000 | 0.000 | 0.000 | 0.700 |
| wb_counter | 0.037 | 0.005 | 0.184 | 0.708 |
| logreg | 0.019 | 0.007 | 0.146 | 0.701 |
| shape_template | 0.145 | 0.222 | 0.740 | 0.588 |
| V1 cotm (softmax) | 0.022 | 0.005 | 0.136 | 0.703 |
| V2 cotm (Helin) | 0.106 | 0.107 | 0.574 | 0.657 |
| V3 ctm | 0.000 | 0.000 | 0.000 | 0.700 |

`shape_template` per format: date db 0.41, time db 0.30, isbn db 0.24 with damage <= 0.01, but
url damage 0.88 (it forces the modal width) *(measured)*. V2's higher repair rate comes with
damage 0.092-0.125 per level, failing the damage bound; its net row accuracy is below doing
nothing *(measured)*. V1 is non-inferior to `logreg` on every level and superior on none; it is
inferior to `wb_counter` on single (-0.036 [-0.058, -0.014]) *(measured)*.

## Confirmation on ipv4 and ipv6 (frozen configurations, run once)

Masked prediction, log-loss / top-1 *(measured)*:

| scorer | ipv4 db | ipv4 hard | ipv6 db | ipv6 hard | pooled log-loss |
|---|---|---|---|---|---|
| modal | 2.318 / 0.315 | 2.272 / 0.314 | 2.996 / 0.261 | 2.959 / 0.262 | 2.636 |
| wb_counter | 2.542 / 0.316 | 2.519 / 0.320 | 3.186 / 0.205 | 3.171 / 0.202 | 2.855 |
| logreg | 1.803 / 0.433 | 1.776 / 0.430 | 2.648 / 0.283 | 2.631 / 0.284 | 2.214 |
| V1 cotm | 1.891 / 0.422 | 1.800 / 0.419 | 2.602 / 0.279 | 2.556 / 0.277 | 2.212 |
| V2 cotm + Helin | 2.283 / 0.422 | 2.136 / 0.419 | 3.710 / 0.279 | 3.787 / 0.277 | 2.979 |
| V3 ctm | 2.241 / 0.371 | 2.213 / 0.356 | 3.006 / 0.240 | 2.996 / 0.237 | 2.614 |

TM minus logreg, log-loss: V1 ipv4 +0.056 [+0.036, +0.075], ipv6 -0.060 [-0.081, -0.038],
pooled -0.002 [-0.017, +0.012]; V2 pooled +0.764; V3 pooled +0.400 *(measured)*. V1 is the only
variant that reaches parity with logreg on unseen formats, and it is better on ipv6 (hex letters,
variable length) *(measured)*; it is not better pooled, and its top-1 is 0.004-0.011 lower
*(measured)*.

Repair (revised search, descriptive): logreg 0.019 exact / 0.000 damage; V1 0.009 / 0.060;
V2 0.013 / 0.684; V3 0.001 / 0.003; `shape_template` 0.006 / 0.722 *(measured)*. No method repairs
ipv4/ipv6 usefully; the TMs' dev-chosen abstention settings transfer worse than logreg's.

## Exploratory: longer training (post hoc, deviation 9; no claim rests on it)

V1's selected configuration with 60 epochs instead of 15, seed-1 datasets, minus logreg on the
same datasets, log-loss *(measured)*: date +0.207 [+0.175, +0.240], time +0.425, isbn +0.520,
**url -0.092 [-0.155, -0.049]** (top-1 +0.007 to +0.008, letters -0.267 [-0.493, -0.078]).
*(reading)* Longer training overfits the near-random fixed-width digits but helps where context
carries real information (url letters). Together with V1's ipv6 result this is the one pattern in
the study where a TM does better than a context-matched linear model: variable-length,
letter-rich formats. It is a hypothesis for a fresh, pre-registered test, not a finding.

## V4: Graph TM

(Repair filled in below when its runs finish.)

## Cost *(measured)*

| scorer | fit + predict per dataset (5 inner folds) | model size (included literals) |
|---|---|---|
| modal, wb_counter | 0.1 s | table |
| logreg | 0.7 s | weights |
| V1 selected (2000 clauses, max 32 literals) | 134 s | 19,449 |
| V3 selected (2000 clauses, window 5) | 315 s | 13,565 |
| V4 selected (500 clauses, depth 1; GPU, contended) | 407 s | not extracted |

## What was not verified

- Hyperparameters beyond the pre-registered grids (for example more epochs, other s, T).
- TM-seed variance for V3 and V4 (V1 only).
- Whether a different repair objective (for example a learned noise model) would make the
  repair stage work; the study allowed one revision and it failed.
- Real-world data: all formats are grammar-generated, so cross-position structure is weak by
  construction.
