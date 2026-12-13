# Phase 3 (locate and repair): results

**Outcome: Fail (inferior)** (pre-registered rule, run once on 2026-12-13). The coalesced TM
system repairs no corrupted row exactly on the test folds. The best non-TM system
(`wb_counter`, gated by the template) repairs more at every level. Phase 3's exit is not met. No
setting is changed and nothing is re-run (stop rule).

| level (DB, test folds) | TM `repair_exact` | reference | difference, one-sided 95% lower bound | TM damage |
|---|---|---|---|---|
| single | 0.000 | 0.173 | -0.173, -0.197 | 0.000 |
| double | 0.000 | 0.037 | -0.037, -0.048 | 0.000 |
| triple | 0.000 | 0.012 | -0.012, -0.018 | 0.000 |

At double and triple the lower bound is above the -0.05 margin, so those levels alone would count
as non-inferior against a reference that repairs very little (floor). Single fails clearly.

Pre-registration: `docs/PHASE3_STUDY.md`, frozen in commit 914a456. Gate and reference:
D-056. Full tables, verbatim from `scripts/phase3_report.py`: `docs/PHASE3_TABLES.md`.

## What the run shows

- **TM alone and TM gated by the template both edit almost nothing.** Every `cotm` system in
  pipelines A and A+T is at or near 0 exact repair on the dev folds.
- **Template filling (B) repairs more, but the scorer barely matters there.** On DB dev data the
  four scorers' B systems are within about 0.02 of each other and of the template alone. B failed
  the gate because its pooled damage, about 0.10, comes from the template on the variable-width
  formats.
- **The plain template, with no learning, remains the strongest repairer on fixed-width data**
  (DB test folds: 0.300 exact with damage 0.006). It is not the reference because its pooled dev
  damage (0.105) breaks the 0.01 limit, through `var_template` on url (damage 0.615).
- **The bar was low.** The reference repairs 0.089 of corrupted DB rows overall. Even the
  template learned from clean rows (an oracle) reaches only 0.14 to 0.46 per format.
- **Hard mode:** the report prints "Match, floor at single, double, triple" for the TM. This is
  0.000 against 0.000 to 0.029 and carries no information. The floor flag was added for this case.
- **isbn negative control:** no system repaired any of the 58 substituted-digit rows, as required.
- **Learned damage model:** without being told, the TM's model puts `^ ! & $ %` at the top of the
  substituted and inserted characters on url. On the other formats digits lead.

## Why the TM did not edit (post hoc, no effect on the outcome)

Computed after the verdict from the cached models; DB, single level, seed 1, p = 0.3, all six
formats, both folds. Not part of the pre-registration.

- The cached TM models reproduce the variant study's clean-character log-loss exactly (date, time,
  isbn, url), so they are loaded correctly.
- Mean surprisal at damaged characters: TM 4.5 nats, `logreg` 7.3, `wb_counter` 9.3. At clean
  characters: 1.6, 1.5, 1.9.
- The damaged position is among the three most surprising for the TM in 159 of 180 rows
  (`logreg` 173, `wb_counter` 175).

The reading we consider likely, not tested: the frozen softmax temperature, chosen on
clean-character log-loss, leaves the TM's probability for an odd character too high to outweigh
the prior cost of an edit, so the damage model learns very low rates and no step has positive
odds. A different temperature or a calibration step might change this; testing that needs a new
pre-registration.

## Limits

- All six formats had been seen before; there is no unseen test format.
- One TM seed. One temperature. Grammar-generated data.
- Pipeline A's damage model was redesigned before the freeze after a review on synthetic strings
  (D-055).

## Records

No deviation after the freeze. 648 datasets per scorer; no task was re-run.

| file (in `results/phase3/`, not tracked) | SHA-256 |
|---|---|
| repair_cotm.jsonl | `2f7f4b6f3119a58b4c6308c5d055617c7832f2ce105e603bf274c4badcf29ca5` |
| fit_cotm.jsonl | `c29132569c1b971ddedec1862e8d54a55f0502b12a8056a141dac0ca2107dfc8` |
| report.md | `c3ce8bb10c060c84109687e3351ac6b5022602827fedc8282b2e78a75007cb55` |

Comparator records: checksums in D-056.
