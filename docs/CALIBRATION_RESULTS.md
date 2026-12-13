# Calibration test: results (exploratory)

**Outcome: Fail (Stage 0)** (pre-registered stop rule, 2026-12-13). Label-free calibration makes
the TM repair some rows: enough on dev fold A but not on fold B,
and the gate required both. Stage 1 and Stage 2 were not
run. No setting is changed and nothing is re-run. The Phase 3 outcome (D-057) stands.

Pre-registration: `docs/CALIBRATION_STUDY.md` (D-061). Full tables: `docs/CALIBRATION_TABLES.md`.

## The gate

Dev subset: DB, single level, p = 0.3, seeds 1-3, six formats, each fold on its own. A TM system
with its own damage model under M1 or M2 had to reach the reference's `repair_exact` minus 0.10,
with damage at most 0.01.

| dev fold | reference (`wb_counter`, A+T) | needed | best eligible TM system | passes |
|---|---|---|---|---|
| A | 0.194 | 0.094 | 0.103 (M2, t = 0) | yes |
| B | 0.225 | 0.125 | 0.071 (M2, t = 0) | no |

**Pre-registered reading.** None of the three fits exactly. The closest is "sharpness matters (C1),
but no label-free calibration finds it", with the qualification that M1 and M2 did repair some rows,
short of the gate on fold B. A borrowed damage model adds little, so damage-model fitting (C2) is
not the main cause. The design said a Fail would rule out calibration as the main cause "under this
configuration"; given the fixed-sharpening diagnostic, what this run rules out is narrower: the two
label-free methods tested.

The code check passed first: the unchanged setting (M0) reproduced Phase 3's paths, first
candidates and damage models on all 144 subset records.

## What the diagnostics show (descriptive; none of this was selectable)

A+T `repair_exact`, best threshold per run with damage at most 0.01, fold A / fold B.

| TM probabilities | own damage model | damage model borrowed from `logreg` |
|---|---|---|
| unchanged (M0) | 0.000 / 0.000 | 0.007 / 0.011 |
| M1, plain temperature | 0.084 / 0.045 | 0.088 / 0.075 |
| M2, robust temperature | 0.103 / 0.071 | 0.117 / 0.094 |
| fixed sharpening, tau 0.5 | 0.139 / 0.142 | not run |
| fixed sharpening, tau 0.25 | 0.183 / 0.176 | not run |

- **The damage model alone does not explain the failure.** Lending the TM `logreg`'s damage model
  with its probabilities unchanged repairs almost nothing.
- **How sharp the TM's probabilities are matters.** Sharpening them by a fixed amount reaches the
  gate level on both folds. The label-free methods mostly did not find that much sharpening:
  their median temperature was 1.19 (flatter than unchanged), and only some inner folds and formats
  came out as sharp as 0.5 (range 0.42 to 1.68).
- **Fixed sharpening is not a remedy that this run establishes.** It was a diagnostic, and the
  threshold shown is the best one by dev labels. It also lifts `logreg` (to 0.278 / 0.247), so it is not
  specific to the TM: it makes a scorer more willing to edit. The TM is below `logreg` in the same
  setting everywhere except M1 on fold A (0.084, and 0.088 with the borrowed
  damage model, against 0.073).
- **Calibration did not help the counting comparator.** `wb_counter` repairs less under M1 and M2
  than unchanged.
- **Finding the damaged position is still weaker for the TM:** top-3 hit rate about 0.84-0.90
  against 0.95-0.97 for `logreg`, under every setting.

## Limits

- Small dev subset (18 datasets per fold); no intervals were computed.
- All data had been seen before. One TM seed.

## Records

One deviation (report loader bug fixed after the freeze, before any calibrated run). Raw files are
in `results/calib/` (not tracked); `stage0.md` there equals `docs/CALIBRATION_TABLES.md`.

| file | SHA-256 |
|---|---|
| repair_cotm_M0.jsonl | `f3392a97b9df47580a8577d218513de8da132abc32ac4055e1338c469dc0c52f` |
| repair_cotm_M0_from-logreg.jsonl | `e7347324f2f2342be2697c2120ab6a45b78f62f83a6ed28efe1d1cfd7f5137c6` |
| repair_cotm_M1.jsonl | `d3db6c0d57e9deda50545143ff9b60d2021f7249ebfd6ff6fb132d8a800952ad` |
| repair_cotm_M1_from-logreg.jsonl | `55d03312ebb5a63d56c8f34bc42e29636181b6cdfa537c6516fcedcce2eb9ebb` |
| repair_cotm_M2.jsonl | `5a79bedbf0e49f3440d04abe50ff561a5e8d9b9637058fe0c0ad4a4e9357747e` |
| repair_cotm_M2_from-logreg.jsonl | `df11e765171ca0a09ad74fed880b823bb9a9e19d49a2518e764b0076bf68f473` |
| repair_cotm_T0.25.jsonl | `70b4bbd4591825bba9b1deba5ed55e0582db748ba765e05e74428a73f7bfddd5` |
| repair_cotm_T0.5.jsonl | `86399c20a0b7d342c587cd2a80d04a6105e20e50e32bf1f63d2093d78eb49252` |
| stage0.md | `65e0e52a61bd086181393cdaf1d1b9f5ccc989bb26aea524fd00c360bf54858f` |
