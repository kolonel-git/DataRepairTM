# Phase 3 (locate and repair): pre-registration

Status: **pre-registration, 2026-12-13 (D-054). No Phase 3 method has been run.** The time stamp is
the commit that adds this file together with the code and tests listed under "Code changes".
Anything changed after a result is seen goes under "Deviations", with the reason, and is written
before the result it affects. Directive: owner, 2026-12-13 (D-053). Uncovered decisions take the
most cautious option and are logged in `docs/DECISIONS.md`.

## Question

Can the coalesced TM (V1) **locate and exactly repair** corrupted rows, learned only from the
corrupted dataset, at least as well as the best non-TM repairer (non-inferiority, margin 0.05),
and better than it (superiority)? The TM is tried alone and as a hybrid with the template. Two
repair formulations are compared on the dev folds only:

- **(a) noisy channel:** a damage model learned without labels. A row is edited only when a
  corrupted-row explanation fits it better than the clean-row explanation.
- **(b) template alignment:** the row is aligned to the learned template, and the scorer fills
  the doubtful positions.

## Scope fixed by the owner (D-053) and how this design implements it

| Owner's scope | Here |
|---|---|
| Report non-inferiority (margin 0.05) and superiority | Both readings, from one primary comparison (below) |
| TM alone, and hybrid with the template | Pipelines A (TM alone), A+T and B (hybrids); see "Scope conflicts" 1 |
| Two formulations, compared on dev folds only | (a) = A and A+T, (b) = B; compared on dev tables only; the test fold scores only the selected system |
| All six formats | date, time, isbn, url, ipv4, ipv6 |
| DB corruption and hard mode, reported separately | DB is primary; hard mode gets the same test and its own label, as a secondary result (Phase 4 preview) |
| Coalesced TM only | V1 frozen at the variant study's selected configuration |
| Comparators get the same repair machinery | `logreg`, `wb_counter` and `modal` each run in A, A+T and B; templates alone are also references |
| Variable-length template for url, ipv4, ipv6 | `var_template` (below), used both as a baseline and as the template inside A+T and B for those formats |
| dot, ini, lisp, obj reserved | Not used |
| 20 processes, unattended overnight, at most about 10 h | Estimate about 3.5 wall-hours; pilot and cut rule below |
| Fail is reported without retuning on test data | Stop rules below |

## Prior exposure (disclosed before any result)

1. **No unseen data.** All six formats and both corruption modes have been run before by every
   comparator and by V1, and their test-fold results have been read: masked prediction
   (`docs/VARIANT_RESULTS.md`, G1 and the confirmation) and both repair searches (G2 and the
   ipv4/ipv6 repair: `logreg` 0.019 exact, `shape_template` 0.006 exact with damage 0.722).
   date, time and isbn were examined row by row in Phase 1. Reviewers printed ipv4/ipv6 rows
   (D-048). ipv4 and ipv6 now move from confirmation into the main pool, so **Phase 3 has no
   confirmatory format**. Cross-fitting prevents selection on scored rows. It does not prevent
   design choices informed by earlier results.
2. **The design is motivated by known failures:**
   - The registered search's row-sum objective double-counted neighbour terms and rewarded edits
     to clean rows. The revised search's sanity gate failed (VARIANT_STUDY, deviation 7).
   - Valid isbn rows ending in `X` cause residual damage (D-044, D-045).
   - `shape_template` forces the modal width on url (damage 0.88).
   - The DB injects the symbols `^ ! & $ %`, which never occur in clean rows (BASELINES section
     4). The noise model can learn this from the data, and it was chosen knowing that. It is not
     told any symbol (see "Noise model").
   - Hard mode's operations are known from `variants/hardmode.py`. The search uses only generic
     edits (substitute, delete, insert), with no swap, truncation or same-class rule.
3. **Frozen scorer settings** from the variant study (chosen there on dev-fold log-loss, the same
   on both folds): V1 2000 clauses, at most 32 included literals, T = 400, s = 5, 15 epochs, TM
   seed 1, softmax head kappa 0.5; `logreg` C = 1; `modal` alpha = 0.1; `wb_counter` has no
   parameters. The 60-epoch V1 is not used (post hoc, and it failed the fresh-format test, D-052).
4. **Design session (2026-12-13)** read code, documents, logs and stored report files, and
   computed per-format mean task times from stored records (cost only, below). It computed no
   other statistic and ran no method.
5. json_small and tinyc (Phase 2c) are not used.

## Data

- Six formats. Modes `db` (artifact DB mutants) and `hard` (frozen `variants/hardmode.py`, same
  originals, fold and corruption draw). Ground truth comes from the DB `original_text`.
- Frozen split `split-v1` (D-036). Fold datasets come from `variants/datasets.make_dataset` (50 rows;
  url 54/46).
- Grid: rates p in {0.1, 0.3, 0.5}, seeds 1-3, levels single/double/triple, folds A and B. That
  is 6 x 2 x 3 x 3 x 3 x 2 = **648 datasets**. All three rates are kept because the ROADMAP
  Phase 3 exit pools over rates, and because the noise model must cope with an unknown p.
- Inside each dataset, the 5 inner folds grouped by row (`variant_run.inner_folds`) are
  unchanged. Every row is scored and repaired with a scorer that did not train on it.

## Scorers

`cotm` (V1), `logreg`, `wb_counter`, `modal`, all with the settings in "Prior exposure" 3, on the
features of `variants/features.py`. A scorer gives a masked distribution
`P(c | context of position p)` over the dataset's alphabet. Only the scorer differs between the
four versions of each pipeline.

## Templates

- **Fixed-width formats** (date, time, isbn): `shape_template`, unchanged.
- **Variable-width formats** (url, ipv4, ipv6): `var_template`, new.
  - Skeleton: the row's non-alphanumeric characters in order, with the alphanumeric fields
    between them. For example, ipv4 `F.F.F.F`; a field may be empty.
  - Accepted skeletons: those carried by at least `MIN_SUPPORT` = 5% of the rows (the existing
    a-priori constant).
  - For each accepted skeleton and field: accepted classes (digit, lower, upper; at least 5%
    support among the field's characters), a length range [min, max] over the supporting rows whose field uses accepted classes only,
    and a fill character (the modal character; its share is taken over the field's characters).
    If no skeleton reaches the support, the most frequent one is kept.
  - A row conforms if its skeleton is accepted and every field is within its range and classes.
  - Repair: minimum-cost alignment (unit costs) to every accepted skeleton. A field is expanded
    into `min` mandatory slots and `max - min` optional slots, and skipping an optional slot costs
    0. The lowest cost wins; ties go to the more frequent skeleton, then the lexicographically
    smaller one. Delimiters are restored exactly; field slots are filled with the field's fill
    character.
- **Routing is a priori.** It follows the ROADMAP's split of formats into fixed-width (Phases 2-4)
  and variable-width (Phase 5), which was fixed before any result. "Template" below means the
  routed template.
- **Clean-template ceiling (ROADMAP, evaluation only).** The routed template is learned from the
  dataset's clean rows (an oracle) and applied to its rows. It is reported next to every number
  and is never used for selection.

## Pipelines (identical for all four scorers)

**Search settings, fixed a priori:**

- `N_POS = 3`, the candidate positions per step;
- `MAX_STEPS = 4`, the cap already registered for the earlier searches. A cap of 3 would mirror the
  triple level, which is generator knowledge.

### A: noisy channel, TM alone (formulation a)

1. **Candidates per step.** One masked pass over the current row gives the surprisal
   `s_p = -log P(x_p | ctx_p)`. At the `N_POS` most surprising positions p (ties to the lower
   index), the hypotheses are listed below. Here `a = x_p` is the observed character, n the
   neighbour (below), `P` is evaluated in the current row and `P'` in the edited row:

   | Edit e | Clean-row hypothesis | Scorer term g(e) | Channel term w(e) |
   |---|---|---|---|
   | substitute a (write b* = argmax over b != a of P(b \| ctx_p)) | some b != a was replaced by a | `log(1 - P(a | ctx_p)) - log P(a | ctx_p)` | `log r_sub + log q_sub(a)` |
   | delete a | a was inserted | `log P'(n | ctx') - log P(n | ctx) - log P(a | ctx_p)` | `log r_ins + log q_ins(a)` |
   | insert before p, or after p (write b*, the argmax at the inserted position) | a character was deleted | `log P'(n | ctx') - log P(n | ctx)` | `log r_del` |
   | none | the row is clean here | 0 | `log(1 - r_sub - r_ins - r_del)` |

   - **The clean character an edit introduces is marginalised.** Its identity is unknown, so its
     term is the probability of any admissible character: `1 - P(a)` for a substitution, and
     `sum_b P(b) = 1` for an insertion. The written character b* is the posterior mode (the
     repair), and it does not enter the evidence. Using `log P(b*)` would add a max-over-b
     bias.
   - **Length is counted once.** For an insertion or deletion the row changes length, so the
     neighbour n is rescored in the edited row. n is the character that follows the edit, or the
     one before it at the row end. Its position and field features carry the length change.
     Rescoring the whole row would count the length once per position, because every position's
     end and field-length features encode it. That is the double counting of the registered
     row-sum search.
   - **A substitution changes no position.** Its neighbours' terms would only repeat the
     interaction already in a's own term, so they are not added.
   - **Identity.** A deletion's g plus the reverse insertion's g equals `-log P(a | ctx_p)`, the
     term of the character the deletion removes.

2. **Noise model (learned without labels).** The channel parameters are
   `theta = (r_sub, r_ins, r_del, q_sub, q_ins)`.
   - **Rates are per character.** Each clean character is independently substituted (r_sub)
     or deleted (r_del), or has a damage character inserted before it (r_ins). q_sub and q_ins
     are distributions over the dataset's alphabet with a Dirichlet(1) prior.
   - **EM.** theta is fitted by EM on the first-step candidate sets of the rows.
     - E-step: each row's responsibilities over {none, its candidates} are proportional to
       `exp(g(e) + w(e))`.
     - M-step: each rate is the responsibility summed over rows, divided by the total number of
       characters of those rows. q_sub and q_ins are the responsibility-weighted counts of the
       observed character, plus 1.
   - **Why every character is counted.** Every character is a damage opportunity, including the
     positions not examined, which carry responsibility 0. This removes the selection bias
     from examining only the most surprising positions. Each row explains at most one event, so
     `r_sub + r_ins + r_del` is at most rows / characters (about 1 / row length), and `w(none)`
     cannot reach its floor.
   - **Correction before any run (review of D-054).** An earlier draft used per-row rates (mean
     responsibilities), `log P(b*)` in the substitution and insertion terms, and initial rates
     of 0.05. On made-up clean dates and IPs, EM then drove the rate sum to 1 and A edited every
     row at every t. A row-sum (whole-row pseudo-likelihood) variant was also tried and rejected
     for the double counting above.
   - Initial values: r = 0.01 each per character, q uniform. EM is monotone, so starting on the
     low-damage side is the cautious choice when more than one fixed point exists. Stop at a
     change below 1e-8 or after 500 iterations.
   - **Per inner fold.** The theta used for the rows of inner fold k is fitted on the out-of-fold
     candidate sets of the other four folds' rows, so no row's own candidates set its channel.
     (The other folds' scores come from models that trained on fold k; this second-order effect
     is disclosed.)
   - Inputs are the rows and the scorer only. There is no clean text, no corrupted-row flag, no
     p, no level and no symbol list. A deleted character's identity comes from the scorer
     (marginalised), not from the channel.
   - **Known limitation.** On made-up clean rows, a scorer that is overconfident out of fold
     (`wb_counter`: median P of the true clean character about 0.02 where the truth is about 0.1)
     still yields rates of about 0.05 per character. A then edits many clean rows at t <= 2,
     while clean-row damage at t = 8 was 0 on all made-up formats. The thresholds t, selected on
     dev, are the only guard; no calibration constant was added.
3. **Path.** At each step the edit with the largest `g + w` is taken, and the step records its
   log-odds against "none", `L = g(e*) + w(e*) - w(none)`. The row is rescored and the search
   continues for up to `MAX_STEPS`; it stops early when `L <= 0`. theta is held fixed after
   step 1.
4. **Output for threshold t.** Follow the path while `L > t`, for t in **{0, 1, 2, 4, 8}** nats.
   This is read off the stored path, with no rerun.

### A+T: noisy channel gated by the template (hybrid, formulation a)

A's path and thresholds, but only rows that the routed template flags (does not conform) may be
edited; all other rows are returned unchanged. This is computed from A's stored paths, at no
extra cost.

### B: template alignment with the scorer filling doubtful positions (hybrid, formulation b)

The routed template flags and aligns the row as in its baseline. Every output position the
template **filled** (a substituted or missing slot) is doubtful if the slot's fill character has a
share below c among the template's supporting rows. Doubtful positions are filled left to right:
each takes the argmax, over the slot's accepted classes, of the scorer's masked distribution in
the current output row. c ranges over **{0.5, 0.8, 1.01}** (1.01 means every filled position).
c = 0 would reproduce the template and is excluded, so a B system always lets the scorer decide
some positions. Conforming rows are unchanged.

### References

- The routed template alone (`shape_template` or `var_template`).
- The 39 comparator systems: {A x 5 t, A+T x 5 t, B x 3 c} x {`logreg`, `wb_counter`, `modal`}.

## Selection (cross-fitted, D-036; `selection.select`)

- One choice per dev fold, shared across formats, modes, levels, rates and seeds, because the
  method cannot know any of them. Each dev fold pools 324 datasets.
- Rule: maximise pooled dev `repair_exact` subject to pooled dev `damage_rate` <= 0.01. Ties go to
  the more conservative system, in this single order: template; then B by c ascending; then A+T
  by t descending; then A by t descending; then scorer name.
  If no system meets the limit, the registered fallback takes the lowest damage.
- **TM system:** chosen per dev fold from the `cotm` systems of the pipelines that pass the
  sanity gate (all 13 if all pass).
- **Reference system:** chosen per dev fold by the same rule from the 40 non-TM systems (template
  alone plus the 39 comparator systems). If the two folds choose differently, the reference record
  set is the cross-fitted mixture, as in the variant study.
- The dev limit stays 0.01 (`DEV_DAMAGE_LIMIT`), the cautious choice: it leaves headroom for the
  test bound of 0.04. It has been infeasible before:
  - Under the registered search, no comparator met it (row-sum damage), and the fallback fired on
    both folds for every scorer.
  - Under the revised search, `logreg` reached 0.013 on the fixed-width DB-single subset of fold A,
    all of it from isbn `X` rows.
  - Here, A at t = 8 edits little and is expected to be feasible. Template-based systems may not
    be: isbn `X` rows, and `var_template`'s clean-row false-flag rate on url's 70 varied originals,
    which is unknown.
  - If the limit binds, the registered fallback applies; the limit is not loosened (see "Scope
    conflicts" 8).
- Choice made on fold A is scored on fold B and vice versa; `selection.check_fold` guards it. The
  report states whether the folds agreed and gives the dev-test gap.

## Sanity gate and stop rule (comparators only; run and recorded before any TM fit)

The variant study showed V1's masked prediction is at best at parity with `logreg` (G1:
+0.083 nats; ipv4/ipv6 pooled -0.002). So a pipeline in which no counting scorer comes near the
reference gives the TM no realistic route to non-inferiority.

- **Gate S, per pipeline X in {A, A+T, B} and per dev fold f.** Each counting scorer is selected
  inside X on fold f by the rule above, and the best of the three is selected the same way. X passes
  on fold f if that system, evaluated on fold f in DB mode, meets both conditions:
  - damage <= max(0.01, D_f), where D_f is the damage of fold f's reference system on the same
    records. A pipeline is not stopped for damage the reference itself incurs.
  - `repair_exact` >= R_f - 0.05, R_f being the reference's on the same records.
  Each fold's gate reads that fold only, so a TM choice never depends on the fold it is scored on
  (an earlier draft pooled both folds; corrected before any run).
- **Stop rule.**
  - If either dev fold has no passing pipeline, nothing more is run. The outcome is **Fail (gate)**,
    reported as "repair at the reference's level is not reached by any pipeline with a counting
    scorer; no TM compute spent".
  - Otherwise the TM is fitted and run in **all three** pipelines, so the owner's "TM alone" arm is
    always measured and appears in the dev tables. The TM system chosen on fold f comes from the
    pipelines that pass on fold f.
  - A gate result licenses no change to pipelines, grids or limits.
- **Diagnostic (reported, not gating):** for A, the fraction of corrupted dev rows whose original
  equals the first-step best candidate, per scorer. This is the earlier rank diagnosis, repeated.

## Primary comparison (exactly one)

- **TM system:** the dev-selected `cotm` system (pipeline and t or c), TM seed 1, cross-fitted.
- **Reference:** the dev-selected best non-TM system, cross-fitted.
- **Data:** DB mode, test folds, per level (single, double, triple). Each level pools the six
  formats, three rates, three seeds and both test folds.
- **Statistic:** `repair_exact`, TM minus reference. Each mutant is averaged over its appearances;
  the paired bootstrap resamples originals within format (`stats.noninferiority`, 10,000
  resamples, seed 1).
  - Non-inferior at a level: one-sided 95% lower bound > -0.05.
  - Superior at a level: `stats.noninferiority(margin=0, alpha=0.025)` lower bound > 0, that is,
    the two-sided 95% CI excludes 0 (D-046).
  - Damage at a level, TM system: `stats.damage_bound` passes. That means a cluster mean <= 0.02
    and max(bootstrap upper, Clopper-Pearson upper) <= 0.04, pooled per level over formats and
    rates (D-036), within DB mode.
- **Outcome label (one, fixed now).** The three levels form an intersection-union test, so no
  correction is needed:

| Label | Condition |
|---|---|
| Fail (gate) | Gate S stopped the study |
| Fail (damage) | damage fails at any level |
| Fail (inferior) | damage passes at all levels; non-inferiority fails at any level |
| **Match** | damage and non-inferiority pass at all three levels; not Superior |
| **Superior** | damage passes and superiority holds at all three levels |

- **Floor flag.** If the reference's test `repair_exact` at a level is below 0.05, that level's
  non-inferiority is marked uninformative in the label (for example, "Match, floor at triple").
- Superiority at only some levels is reported next to the label and does not change it.
- **Phase 3 exit:** met if the label is Match or Superior. Phase 4 and 5 exits are not decided
  here: they also need detection, rule faithfulness and per-group references.

## Secondary results (descriptive; none can change the label)

1. **Hard mode:** the primary test repeated with the same selected systems, with its own label
   (Phase 4 preview).
   - Length-preserving and length-changing mutants reported separately.
   - isbn substitution is a negative control.
   - The symbol probes are not references.
2. **ROADMAP literal exit:** the TM system against the routed template alone, per level, DB and
   hard.
3. **Same machinery:** the TM system against each counting scorer in the same pipeline, at that
   scorer's own dev-selected parameter in that pipeline. This isolates the scorer.
4. **Dev-only tables** for all 52 systems, per mode and level: formulation (a) against (b), and TM
   alone (A) against the hybrids. These are the owner's dev-fold comparison; no test numbers for
   unselected systems.
5. Per format and per format group (fixed, variable); not powered.
6. For every reported system:
   - detection F1, locate F1, `row_accuracy`, `valid_rate_corrupted`, edit-distance reduction;
   - the clean-template ceiling;
   - for B, the fraction of corrupted rows where the scorer changed the template's output
     (attribution).
7. **Learned channel**, per format and mode: mean r_sub, r_ins, r_del, and the five most likely
   characters of q_ins and q_sub. This shows what the model learned without being told.
8. **Cost:** wall time per stage, and model size.

## Stop rules after the run

- The report script runs once on the frozen records. A crashed task is rerun unchanged (every
  component is seeded).
- No pipeline, grid, limit, epoch, kappa or scorer setting changes after any test number is seen.
- After any Fail: report it, then move to the TM rule study and analysis (D-053). Any repair
  follow-up needs a new pre-registration.

## Code changes (before any run; `baselines.py`, `selection.py`, `stats.py`, `hardmode.py` unchanged)

1. **`src/datarepair/variants/vartemplate.py` (new):**
   - `skeleton(row)`;
   - `learn_var_template(rows, min_support=MIN_SUPPORT)`;
   - `VarTemplate.conforms(row)`;
   - `var_template(rows, teach) -> TemplateRepair` (rows, flags, filled positions with shares);
   - `fixed_template(rows, teach)`, a copy of `baselines._align` that also returns the filled
     output positions (a test asserts identical output strings);
   - `template_repair(fmt, rows, teach)` (routing), `FIXED`, `VARIABLE`.
2. **`src/datarepair/variants/phase3.py` (new):**
   - `candidates(rows, scored)`, `Scored` (cached masked log-probabilities);
   - `Channel` (per-character rates), `fit_channel(cand_sets, n_classes)`;
   - `search_a(rows, scored, channel, first) -> paths [(row, L)]`;
   - `apply_a(row, path, t)`;
   - `fill_b(rows, template, scored, c)`;
   - constants `N_POS`, `MAX_STEPS`, `T_GRID`, `C_GRID`.
   - None of these functions receives clean rows.
3. **`src/datarepair/variants/tm_coalesced.py`:** `save_pool`, `load_pool` (bit-packed include
   masks, integer weights) and `scorer_from_pool`. The scorer is otherwise unchanged.
4. **`scripts/phase3_run.py` (new),** reusing `variant_run.inner_folds`, `dataset_specs` and
   `_build`. Tasks are ordered longest first (url, ipv6, then the rest); output is resumable JSONL
   in `results/phase3/` (gitignored).
   - **Stage `fit`** (cotm only): five inner-fold `ClausePool`s per dataset are cached in
     `results/phase3/pools/`. The rule study reuses them.
   - **Stage `repair`** (per dataset and scorer): counters are refitted (under 1 s), TM pools are
     loaded. The stage runs, in order: first-step candidates for all rows; EM per inner fold; A
     paths; B outputs for every c; the template output and flags; the clean-template ceiling
     output. It stores per row: id, input, A path with L, B outputs, template flag and the channel
     parameters. The original is stored for scoring only.
5. **`scripts/phase3_report.py` (new):**
   - outcome records per system (A and A+T over t, B over c, template) via
     `metrics.row_outcomes`;
   - per-dev-fold selection with `selection.select`, and the reference selection;
   - gate S, with a `--gate-only` mode that reads comparator records only;
   - the primary label, using `stats.noninferiority` and `stats.damage_bound`;
   - the secondary tables;
   - the report is written to `results/phase3/report.md`.
6. **`tests/test_phase3.py` (new):**
   - `var_template`: every clean row of a synthetic single-skeleton set conforms; a deleted or
     substituted delimiter and a deleted field character are repaired; optional slots are
     skipped at cost 0; tie order is deterministic.
   - Template wrapper: output strings equal `baselines.shape_template` on fixed-width data.
   - Channel:
     - on synthetic rows with insertions of an unseen character, q_ins concentrates on it;
     - **equivariance:** renaming characters within their class (a bijection) leaves edits
       unchanged up to the renaming, which shows that no symbol is hard-coded. The test uses
       `wb_counter` or a stub scorer on tie-free synthetic rows and exercises the channel, EM
       and search, not `cotm`: renaming reorders the alphabet and so changes a TM's training
       run;
     - EM output does not depend on the dataset's clean rows (shuffled `clean` gives identical
       outputs);
     - the candidate terms: a substitution's g is `log(1 - P(a)) - log P(a)`; a deletion's g
       rescores one neighbour; a deletion's g plus the reverse insertion's g is `-log P(a)`;
     - **regression, no collapse:** cross-fitted `wb_counter` and `logreg` on made-up clean
       random dates and IPv4 rows. Every fold's `w(none) > log 0.5`, and A at t = 8 edits at
       most 10% of the clean rows. The per-row draft failed both, editing 100%.
   - A:
     - thresholds are nested (a larger t edits a subset of rows), and L > 0 on every recorded
       step;
     - no row is scored by a model that trained on it, and no row's channel saw its own
       candidates;
     - `MAX_STEPS` is respected.
   - A+T equals A on flagged rows and the input on conforming rows.
   - B:
     - changes only template-filled positions;
     - with no doubtful position it equals the template;
     - the filled character is in the slot's accepted classes.
   - `ClausePool` save and load round-trip gives identical class sums.
   - Report on synthetic records:
     - selection never reads test-fold records (`check_fold`);
     - every label is produced (Fail gate, Fail damage, Fail inferior, Match, Superior);
     - the floor flag;
     - gate pass and fail;
     - the reference mixture when the folds disagree.
   - Regression: `variant_run` g1/g2 and existing tests unchanged.

## Order of work

1. Implement the code and tests; all tests pass; commit them with this file. That commit is the
   time stamp.
2. **Pilot (time only).** Stage `fit` plus `repair` for cotm on one url and one ipv6 dataset
   (db, single, p = 0.3, seed 1, fold A). Record the times and the projection; open no metric.
3. Stage `repair` for the templates and the three counting scorers on all 648 datasets.
4. `phase3_report.py --gate-only`: record the comparator selection, the reference and gate S in
   `docs/DECISIONS.md`, and commit. If no pipeline passes: stop (Fail (gate)), report, and go to
   the rule study.
5. Stage `fit` for cotm on all 648 datasets, then stage `repair` for cotm in all three pipelines
   (only passing pipelines are selectable).
6. Run `phase3_report.py` once. Write `docs/PHASE3_RESULTS.md`, update DECISIONS and the overview
   PDF; commit locally, no push.

## Compute (measured on this laptop, 20 processes, from stored records)

- **V1 fit, 15 epochs, 5 inner folds per dataset** (`g1_cotm.jsonl`, 20 processes): date 64 s,
  time 56, isbn 97, url 318 (max 384), ipv4 101, ipv6 231 (`g1_tm_confirm.jsonl`).
  - A set of six formats takes 867 CPU-s. There are 108 sets (2 modes x 3 levels x 3 rates x 3
    seeds x 2 folds).
  - Total: about 93,600 CPU-s = **26 CPU-h, about 1.3 wall-h** on 20 processes, plus a tail of at
    most about 7 min.
- **TM repair stage.** The revised search added about 30-115 s per dataset over the fit
  (`g2v2_cotm.jsonl` minus `g1_cotm.jsonl`: date 35, time 30, isbn 55, url 112), at about 3 masked
  row passes per step. Pipeline A needs about 10 passes per step (3 positions, deletions and
  insertions), so allow about 3.5 times that, about 1.2 times the fit time. B adds one pass per
  row per c.
  - The increment mixes concurrency levels (g2v2 ran on 8 processes, g1 on 20), so it is
    probably an underestimate. The pilot and the cut rule cover this.
  - Total: about **30 CPU-h, about 1.5 wall-h**.
  - Thresholds, A+T and EM reruns cost nothing extra: they are read from stored paths and
    candidate sets on cached pools.
- **Comparators:** `logreg` repair about 1-2 s per dataset under the revised search, so about
  5 s here. 648 x 3 scorers is about 3 CPU-h, about 10 min wall. Templates and the ceiling take
  seconds.
- **Total about 3.5 wall-h**, inside the 10-hour window. Cached pools need about 2.5 MB per dataset,
  about 1.6 GB in all (gitignored).
- **Cut rule, declared now.** If the pilot projects the TM stages above 7 wall-hours, p = 0.1 and
  0.5 are dropped for **every** method, so pairing is kept. Only p = 0.3 is run, and that is
  reported as a narrowing of the ROADMAP pooling. No other cut is allowed.
- **TM seeds.** Seed 1 only. G1 showed the scorer stable across seeds 1-3. Repair variance over TM
  seeds is not measured, and that is stated as a limitation.

## Scope conflicts and how they are resolved

1. **"TM alone and hybrid" crossed with "two formulations" is not a full 2 x 2.**
   - Formulation (b) aligns to the template, so it is a hybrid by definition and has no TM-alone
     form.
   - Resolution: three pipelines. A is (a) alone, A+T is (a) gated by the template, and B is
     (b). The TM-alone question is answered by A on the dev folds; A competes in selection like
     the others.
2. **"Exactly one primary" against "DB and hard reported separately".** DB is primary, because
   Phase 3 in the ROADMAP is defined on the DB. Hard mode gets the same test and its own label,
   and is reported separately as secondary (Phase 4 preview).
3. **`shape_template` as the comparator is undefined for url, ipv4 and ipv6** (it forces one
   width). Resolution: `var_template`, routed a priori by the ROADMAP's fixed/variable split. The
   ROADMAP's literal "non-inferior to `shape_template`" is kept as secondary 2.
4. **The primary reference is stricter than the ROADMAP exit.** It is the best non-TM system,
   comparators in the same pipelines included, not the template alone. A TM hybrid could
   otherwise pass by falling back on the template. The owner's goal (D-046) is to beat counting,
   and "same machinery for comparators" implies that the counters in the hybrids belong to the
   bar.
5. **Selection on dev labels versus "no knowledge of which rows are corrupted".** The channel is
   label-free. The thresholds t and c, and the pipeline, are chosen with dev-fold labels, as every
   earlier threshold was. That is hyperparameter selection under the approved protocol, not
   learning.
6. **ipv4 and ipv6 were reserved as confirmatory** (SPLIT_DESIGN step 9). "All six formats count"
   moves them into development, so no confirmatory format remains.
7. **The hard-mode floor.** Earlier results put every method near 0 on hard mode. A non-inferiority
   "Match" there can be 0 against 0, so the floor flag marks it.
8. **The dev damage limit.** 0.01 was infeasible before: for every comparator under the
   registered search, and at 0.013 from isbn `X` under the revised one. It is kept for selection
   as the cautious choice, with the registered fallback. The gate's damage condition is relative
   to the reference's dev damage, so the gate cannot stop the study over damage that every
   method shares.
9. **The TM-alone arm against the gate.** A gate that dropped A would remove the owner's
   "TM alone" arm. Once any pipeline passes, the TM runs in all three pipelines; the gate only
   restricts which pipelines can be selected for the primary comparison.
10. **Rates.** The variant study used p = 0.3 only. Here p in {0.1, 0.3, 0.5} matches the ROADMAP
    pooling. The declared compute cut falls back to p = 0.3.

## Not covered

- Detection-gate and rule-faithfulness exits (Phases 2 and 4), the Phase 6 grid (five seeds), and
  TM-seed variance of repair.
- Unseen formats: none remain with mutation DBs.
- Real-world data: all formats are grammar-generated.

## Deviations

None yet. Each entry will be written before the result it affects.
