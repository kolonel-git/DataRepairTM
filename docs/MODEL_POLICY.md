# Model policy: which model for which task

Reference for every session on this project. Goal: spend the strongest model only where
judgement is hard, and push mechanical or well-specified work to cheaper models.

## Models available

| Tier | Model (API id) | Use for |
|---|---|---|
| Cheap | Haiku 5.5 (`claude-haiku-5-5`) | Mechanical, bounded, easy to verify |
| Default | Sonnet 5.5 (`claude-sonnet-5-5`) | Normal implementation and debugging |
| Strong | Opus 5.5 (`claude-opus-5-5`) | Design with trade-offs, hard debugging, review |
| Top | Fable 5.1 (`claude-fable-5-1`) | **Not used.** All Fable-tier work goes to Opus (user decision, 2026-12-03) |

## How switching actually happens

I cannot silently swap my own model mid-turn. Automatic routing is done by **delegation**:

1. The main session stays on the default (Sonnet). Do not flip it per task: `/model` changes
   reset the prompt cache and cost more than they save on short tasks.
2. When a task falls in another tier, I spawn a subagent with the `model` parameter of the
   Agent tool (`haiku`, `sonnet`, `opus`; never `fable`) and a complete, self-contained brief. Its
   report comes back and I check it before relying on it.
3. Switch the whole session (`/model`, or `/model opusplan` for Opus in plan mode and Sonnet
   when executing) only when a long stretch of work is all in one tier, such as a multi-hour
   Phase 2 design session.
4. When I delegate or recommend a switch, I say so in one line: which tier, why.

## Task routing

### Haiku: delegate (mechanical, bounded, verifiable)

- Locating code: "where is X defined", listing files, grep sweeps (also the `cavecrew-investigator`
  agent).
- Running `pytest`, `ruff`, or the grid runner and summarising pass/fail and numbers.
- Reading logs or result files and extracting figures into a table.
- Formatting, renames, import fixes, docstrings, comment cleanup, typos.
- Adding tests for behaviour that is already fully specified (for example "one test per
  format for this existing function").
- Converting result JSON/CSV into markdown tables.
- Drafting commit messages and PR text from a given diff.
- Updating docs to reflect changes that are already decided.

Acceptance: the output is checkable by running a command or comparing to a spec. If I cannot
verify it cheaply, it does not belong here.

### Sonnet: default (well-scoped implementation)

- Writing and extending harness code: loaders, metrics, grid runner, result aggregation.
- Phase 1 baselines: do-nothing, position consensus, shape template, nearest neighbour,
  n-gram language model, scikit-learn masked-position predictors.
- Scoped debugging with a reproducible failure.
- Refactors within one or two modules, with tests as the safety net.
- Tests for new behaviour, docs, ROADMAP updates, progress logs.
- Plots and tables for experiment results.
- Wrapping the carried-over `core/` (Binarizer, TM wrapper, rule extraction) with renamed terms.

### Opus: escalate (judgement, design, hard bugs)

- TM formulation: what the classes are, per-position vs shared model, feature encoder design,
  clause and threshold settings strategy.
- Repair design: alignment for insertions and deletions, how detection feeds repair, how to
  limit damage to clean rows.
- Hard debugging: Sonnet failed twice on the same bug, or the failure is non-deterministic or
  numerical.
- Experiment design: splits, what is tuned where, ablation selection, power of seed counts.
- Code review of the core learner and the evaluation path before results are trusted.
- Any change touching the denoising loop or label-noise handling.

### Pivotal work (formerly Fable tier): delegate to Opus

Fable is switched off for this project. Everything below goes to Opus, with a brief that says
the task is pivotal so it checks its own reasoning and states uncertainty.

- Deciding what the results actually show, and what we may claim in a write-up.
- Shortcut and leakage analysis: is the TM learning the format or the corruption generator
  (`^ ! & $ %`)? Is any ground truth leaking into training?
- Architecture rethinks, such as abandoning per-position TMs, or changing the problem framing.
- Final review of the paper-style write-up and the statistical tests.
- Settling a dispute between two earlier conclusions.

Budget guard: keep pivotal Opus calls to a few per phase. If it is not a decision that changes
what we build or claim, use a lower tier.

## Escalate when

- Two failed attempts at the same problem on the current tier.
- The problem has several plausible designs and the choice is not obvious.
- A result looks too good (very high repair rate on the DB corruption), or contradicts the
  baselines.
- The task touches evaluation integrity: ground truth, splits, tuning on scored rows.
- I am about to state a conclusion that the write-up will depend on.

## De-escalate when

- The remaining work is typing: apply an already-decided design across files.
- Running and summarising experiments with fixed code.
- Any step where a command can verify the result.

## Delegation rules (what I owe a subagent)

- Brief names the files, the exact task, and what "done" looks like. No "based on the above".
- Give read-only tasks to read-only agents. One writer per set of files.
- Results from a cheaper model are claims, not facts. I re-run the tests or spot-check the
  output before telling you it works.
- Never delegate an evaluation-integrity judgement downward. Delegate the labour, keep the call.

## Mapping to the roadmap

| Roadmap step | Main model | Delegate to Haiku | Escalate to |
|---|---|---|---|
| Phase 0 harness (done) | Sonnet | test runs | none |
| Phase 1 baselines | Sonnet | grid runs, tables, lint | Opus if a baseline's design is unclear |
| Phase 2 signature learner | Opus (design), Sonnet (code) | experiment runs, log reading | Opus (pivotal) for the shortcut check |
| Phase 3 locate and repair | Opus (alignment design), Sonnet (code) | sweeps, tables | Opus for review |
| Phase 4 hard mode | Sonnet | corruption variants runs | Opus (pivotal) for what degradation means |
| Phase 5 variable length | Sonnet, Opus for field-aware features | sweeps | Opus |
| Phase 6 experiments and write-up | Sonnet (runs, plots) | tables, formatting | Opus (stats and claims) |

## Cost notes

- Delegating spawns a cold context: for tiny tasks (one file read, one edit) do it inline.
- Subagent tool output stays out of the main context, which is the main saving.
- Keep briefs short but complete; most of a subagent's cost is the context it has to rebuild.
- Review this file after each phase and adjust tiers based on what actually went wrong or
  wasted money.
