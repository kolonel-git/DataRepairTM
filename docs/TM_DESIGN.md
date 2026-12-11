# Phase 2 Tsetlin Machine design (proposal)

> **Superseded (2026-12-11, D-046).** The position-only encoder below makes the TM identical to a
> per-position modal-class counter, and dropping right context, bigrams and length features
> (lines on "Length is handled through the END target") removed the signal the owner's goals
> need. Replaced by the context features of `docs/VARIANT_STUDY.md`. Kept as a record.

Status: **approved by the user 2026-12-10 with the three recommended decisions (D-041). Steps 1-4 implemented (D-042).** Produced by a read-only design
review (DECISIONS P-5). *(V)* = verified by the reviewer with prototype runs; *(checked)* = re-checked
by the implementing session; *(U)* = unverified. Prototype numbers come from a scratch split
(numpy RNG, one fold, seed 1) and are not dev-fold selection; they must not be used to choose
configurations.

## Headline findings
- date and time pass the detection gate (F1 1.00, clean-row flag rate 0.00) but row flags agree
  with `probe_symbol_or_length` on 1.00 of rows *(V)*: on this data the TM reproduces the template
  detector.
- isbn fails at p = 0.1 for every configuration tried (F1 about 0.91) *(V)*. All false flags are valid
  rows ending in `X` *(V)*. 9 isbn originals end in `X`: 2 in fold A, 7 in fold B *(checked)*. They
  recur in every seed, so pooling seeds does not remove the effect. Settings that reduce these
  flags lower F1 elsewhere; no shared configuration passed all three formats in the prototype *(V)*.
- The Phase 2 damage gate is vacuous for a detection-only method: rows are returned unchanged, so
  `evaluate` gives damage 0 *(checked in metrics.py)*. The clean-row flag rate is reported as a
  preview of Phase 3 damage instead.

## Formulation
- One shared TM per dataset, multi-class over character class, position as feature. One example
  per position of `row + END`; target = class of that position (`d` for digit, each non-digit
  character its own class, `?` for classes seen < 2 times, `END`). No exact-character target in
  Phase 2 (digits are unpredictable; the cause of masked-baseline damage, D-019, D-030).
- Position flag ("argmax" rule): observed class is not the top class by margin > θ·T. Row flag =
  any position flagged; suspects = flagged positions. θ is a grid value chosen on dev folds.
- Length is handled through the END target. No position-from-end feature and no right context
  (they reveal where the row ends). Neighbour-class context is an ablation only (worse on date
  *(V)*). No class bigrams, length bucket or global flags (they encode the shortcut directly).

## Noise handling
5-fold out-of-fold training within the dataset; each round drops flagged rows from training
folds; rounds in {2, 3} (two rounds beat one on isbn *(V)*). Drop, not down-weight (TMU `fit` has
no sample weights *(V)*). Guard: keep at least 50% of rows per round (without it a fit crashed on
isbn triple p = 0.5 *(V)*). Reported flags come from one final TM on the kept rows; its agreement
with out-of-fold flags (0.98-1.00 *(V)*) is reported on every dataset.

## Rules and faithfulness
- Full clause set reproduces TMU class sums exactly *(V)*, so faithfulness is defined on a reduced
  set R_k: top-k clauses per class by |weight|, k = smallest of {1, 2, 4, 8, 16} reaching the
  target (fixed procedure, not tuned).
- Faithfulness = fraction of all rows where the R_k row flag equals the final TM's flag, >= 0.95.
  Agreement, not reproduction: a rule set that flags everything reproduces 100% of flags *(V)*.
  Reproduction is reported as a secondary number, with rule count, literals per rule, and k.
- k = 4 gave 20-40 rules of 6-9 literals, agreement 0.98-1.00 *(V)*. Position literals are rendered
  as sets (`class '-' FOR: pos in {7}`), a lossless rewrite.

## Grid and runtime
48 configurations, shared across formats, levels and rates: clauses per class {40, 100}, T {20,
50}, s {3, 5}, θ {0, -0.25, -0.5}, rounds {2, 3}. Fixed now: epochs 30, K = 5, argmax rule, drop cap
50%, min_count 2. About 4-9 s per dataset per configuration *(V)*; full protocol about 13k runs,
about 25 CPU-hours *(U)*. Same seeds give identical flags *(V)*; TMU seed per fit
= base + 100 * round + fold, always >= 1.

## Reuse
`carryover/` `TMState` and classifier wrapper (pass the class list explicitly), and `rules.py`
(`Rule`, `extract_rules`, `evaluate_rule`, `rules_match_model`) with new literal rendering. Not
the `Binarizer` (position-free n-grams for language identification).

## Disclosures
- Report row agreement with `probe_symbol_or_length` and `probe_position_support` on every
  dataset; where it is about 1.00, write "reproduced the template detector", never "learned the
  format".
- The `X` finding came from prototype runs on the data before selection; disclose it as a known
  prior. min_count and the drop cap are fixed before any dev-fold run.
- Determinism across machines or thread counts is unverified.
- A format-specific isbn fix would break the one-shared-configuration rule; if isbn fails, report it.

## Implementation order
1. `tm_encode.py` (encoder, END, min_count). 2. `tm_model.py` (wrapper, fixed class list,
NumPy class sums equal TMU's). 3. `tm_detect.py` (flags, out-of-fold rounds, drop cap, `Repair`).
4. `tm_rules.py` (extraction, R_k, faithfulness, rendering). 5. Runner entry with configurations and
selection. 6. Report table: TM, `shape_template`, both probes, probe agreement, clean-row flag
rate, rule statistics, out-of-fold agreement.

## Decisions (approved 2026-12-10, D-041)
Approved as recommended: (1) accept and disclose the isbn failure; (2) faithfulness requires both
row agreement >= 0.95 and reproduction >= 0.95 on R_k; (3) Phase 2 damage gate replaced by a
reported clean-row false-alarm rate. Options as presented:
1. isbn: accept a likely, disclosed Phase 2 failure, or first explore a minority-class acceptance
   rule (per-class thresholds from the TM's own class sums; risk: injected symbols earn low
   thresholds too).
2. Faithfulness definition: row agreement >= 0.95 on R_k.
3. ROADMAP: Phase 2 damage gate is vacuous for detection only; report clean-row flag rate.
