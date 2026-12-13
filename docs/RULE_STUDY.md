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
