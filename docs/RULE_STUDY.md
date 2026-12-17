# Are the TM's rules readable? (descriptive study after Phase 3, D-053, D-058)

Plan written 2026-12-13 before any rule was looked at. Descriptive: no pass or fail claim, no new
training, no change to any earlier result.

**Material.** The cached Phase 3 pools (V1, 2000 clauses, at most 32 literals, 15 epochs) of DB
mode, single level, p = 0.3, seed 1, both folds, five inner folds, six formats.

**Measures.**
1. Size: non-empty clauses, literals per clause (median), share of negated literals.
2. Compression: keep for each character only its k clauses with the largest absolute weight,
   k in {1, 2, 4, 8, 16, 32, 64, 128}. Report top-1 agreement with the full model, and top-1
   accuracy, on clean rows the model did not train on.
3. Readability bar, taken from the Phase 2 exit: the smallest k with at least 95% agreement.
4. Examples: the three highest positive-weight clauses for the most frequent character of date and
   of url (fold A, inner fold 0), printed with feature names. Chosen by this rule, not by hand.

## Results (2026-12-13)

**The pre-set readability bar is not met.** For no format do the 128 heaviest clauses per
character reproduce 95% of the full model's top choices. On five formats a subset of 4 to 64
clauses per character comes within 0.02 of the full model's top-1 accuracy, though not of its exact
choices; full accuracy there is only 0.29 to 0.58, so much of the disagreement may be between wrong
guesses (not measured). url does not (0.91 against 0.96).

About 1,900 of the 2,000 clauses are non-empty. Most literals are negations (84-95% of all
literals). Clauses on date, time and isbn are short (median 2 literals), but the answer is the
weighted vote of many of them. The top date rule has one positive condition (the left neighbour is
a separator) plus exclusions; the url rules are long lists of exclusions.

This concerns this model (V1, 2000 clauses, 15 epochs; cached models for DB, single level, p =
0.3, seed 1) and this way of compressing it (largest absolute weight). Smaller models trained for
readability, or a better selection of clauses, were not tried.

**Correction.** The first run also ranked empty clauses, which never fire but can carry large
weights, so they took places among the top k. The plan did not say how to treat them. The script now
ranks non-empty clauses only, as the example selection already did. No agreement figure moved by more than 0.02
and the verdict is unchanged (D-059).

Rules print feature names: `l1`/`r1` neighbouring character, `k_` its class (`d` digit, `l` lower,
`u` upper, `o` other), `start`/`end` position, `f_` place within a field.

### Size

| format | non-empty clauses | median literals | negated share |
|---|---|---|---|
| url | 1931 | 13 | 0.95 |
| ipv6 | 1953 | 19 | 0.95 |
| ipv4 | 1898 | 4 | 0.90 |
| date | 1872 | 2 | 0.86 |
| time | 1857 | 2 | 0.84 |
| isbn | 1879 | 2 | 0.88 |

### Top-k clauses per character: agreement with full model / top-1 accuracy

| format | characters | full accuracy | k=1 | k=2 | k=4 | k=8 | k=16 | k=32 | k=64 | k=128 | smallest k >= 95% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| url | 2271 | 0.96 | 0.17 / 0.16 | 0.23 / 0.22 | 0.34 / 0.33 | 0.45 / 0.44 | 0.56 / 0.55 | 0.70 / 0.68 | 0.82 / 0.81 | 0.92 / 0.91 | none |
| ipv6 | 1842 | 0.29 | 0.19 / 0.15 | 0.26 / 0.20 | 0.30 / 0.24 | 0.34 / 0.26 | 0.37 / 0.28 | 0.39 / 0.28 | 0.44 / 0.28 | 0.49 / 0.29 | none |
| ipv4 | 952 | 0.42 | 0.25 / 0.22 | 0.33 / 0.28 | 0.38 / 0.33 | 0.47 / 0.37 | 0.48 / 0.37 | 0.49 / 0.37 | 0.56 / 0.40 | 0.65 / 0.41 | none |
| date | 700 | 0.58 | 0.35 / 0.31 | 0.40 / 0.35 | 0.49 / 0.44 | 0.56 / 0.50 | 0.60 / 0.51 | 0.66 / 0.57 | 0.74 / 0.59 | 0.76 / 0.60 | none |
| time | 560 | 0.38 | 0.31 / 0.27 | 0.37 / 0.28 | 0.46 / 0.36 | 0.50 / 0.37 | 0.53 / 0.38 | 0.57 / 0.37 | 0.64 / 0.38 | 0.67 / 0.39 | none |
| isbn | 910 | 0.30 | 0.25 / 0.22 | 0.32 / 0.25 | 0.34 / 0.28 | 0.35 / 0.28 | 0.38 / 0.27 | 0.40 / 0.28 | 0.49 / 0.29 | 0.57 / 0.31 | none |

### Example rules

- **url**, character `/`, weight +36: NOT l2='\n' AND NOT l2='S' AND NOT l2='V' AND NOT l1='g' AND NOT l1='q' AND NOT r1='.' AND NOT r1='2' AND NOT r2='Y' AND NOT r2='t' AND NOT k_l2='l' AND NOT k_r1='d' AND NOT start=0 AND NOT start=2 AND NOT start=11 AND NOT start=15 AND NOT end=3 AND NOT end=4 AND NOT end=24 AND NOT end=37 AND NOT field=9 AND NOT f_end=8
- **url**, character `/`, weight +35: k_l2='l' AND NOT l2='?' AND NOT l2='a' AND NOT l2='t' AND NOT r1='o' AND NOT r1='t' AND NOT r2='&' AND NOT r2='/' AND NOT r2='=' AND NOT r2='A' AND NOT r2='p' AND NOT k_r1='o' AND NOT k_r1='<s>' AND NOT k_r2='u' AND NOT start=9 AND NOT start=39 AND NOT end=1 AND NOT end=10 AND NOT end=14 AND NOT end=16 AND NOT end=23 AND NOT f_off=5 AND NOT f_end=4 AND NOT f_len=6 AND NOT f_len=7
- **url**, character `/`, weight +35: NOT l2='K' AND NOT l2='d' AND NOT l2='t' AND NOT l1='$' AND NOT l1='6' AND NOT l1='Y' AND NOT l1='z' AND NOT r1='/' AND NOT r1='6' AND NOT r1='F' AND NOT r1='b' AND NOT r1='d' AND NOT r1='h' AND NOT r1='t' AND NOT r1='y' AND NOT r2='8' AND NOT r2='=' AND NOT r2='V' AND NOT k_l2='d' AND NOT k_l1='u' AND NOT start=9 AND NOT start=12 AND NOT start=13 AND NOT end=32 AND NOT field=6 AND NOT f_off=10 AND NOT f_end=0 AND NOT f_end=7 AND NOT f_len=3 AND NOT f_len=6
- **date**, character `0`, weight +51: k_l1='o' AND NOT l1='^' AND NOT start=9 AND NOT start=36 AND NOT f_end=0 AND NOT f_len=7
- **date**, character `0`, weight +46: k_l2='d' AND NOT l2='$' AND NOT l1='!' AND NOT r1='0' AND NOT r1='1' AND NOT r1='2' AND NOT r1='7' AND NOT r1='8' AND NOT r1='<s>' AND NOT r2='$' AND NOT r2='2' AND NOT r2='5' AND NOT k_l1='</s>' AND NOT start=30 AND NOT end=3 AND NOT end=6 AND NOT end=7 AND NOT end=12 AND NOT end=13 AND NOT end=18 AND NOT end=19 AND NOT f_len=4
- **date**, character `0`, weight +41: f_end=1 AND NOT l2='</s>' AND NOT r1='0' AND NOT r2='^' AND NOT k_r2='</s>' AND NOT start=7 AND NOT start=9 AND NOT start=12 AND NOT end=30 AND NOT field=8 AND NOT f_off=7 AND NOT f_end=7
