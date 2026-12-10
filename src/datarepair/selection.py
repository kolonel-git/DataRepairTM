"""Pre-registered configuration selection on a dev fold (docs/SPLIT_DESIGN.md, steps 4-5).

Rule (fixed before any TM run): one configuration per dev fold, shared across formats, levels
and rates. Maximise a pooled dev objective subject to a pooled dev constraint <= 0.01; ties go to
the smaller model. If no configuration meets the limit, take the lowest constraint value.

- Phase 3 and later (repairing methods): objective `repair_exact`, constraint `damage_rate`.
- Phase 2 (detection only, D-043): objective `detect_f1`, constraint `false_alarm_rate`, because
  a method that never edits has constant `repair_exact` and `damage_rate`.
The guard refuses any record whose original belongs to another fold.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from .metrics import pooled_scores
from .splits import load_split

DEV_DAMAGE_LIMIT = 0.01


class LeakageError(RuntimeError):
    """A test-fold original reached the selection code."""


def check_fold(records: Sequence[dict], dev_fold: str) -> None:
    split = load_split()
    for r in records:
        if r["fold"] != dev_fold or split[r["fmt"]][r["original"]] != dev_fold:
            raise LeakageError(
                f"record from fold {r['fold']!r} ({r['fmt']}) in selection for {dev_fold!r}")


def select(
    dev_records: Mapping[str, Sequence[dict]],
    sizes: Mapping[str, float],
    dev_fold: str,
    damage_limit: float = DEV_DAMAGE_LIMIT,
    objective: str = "repair_exact",
    constraint: str = "damage_rate",
) -> tuple[str, dict[str, dict]]:
    """Pick a configuration name from per-configuration dev records. Returns (name, scores)."""
    scores = {}
    for name, recs in dev_records.items():
        check_fold(recs, dev_fold)
        scores[name] = pooled_scores(recs)

    def nan0(x: float) -> float:
        return 0.0 if math.isnan(x) else x

    feasible = [n for n, s in scores.items() if nan0(s[constraint]) <= damage_limit]
    if feasible:
        top = max(nan0(scores[n][objective]) for n in feasible)
        tied = [n for n in feasible if nan0(scores[n][objective]) == top]
        best = min(tied, key=lambda n: (sizes[n], n))
    else:
        best = min(scores, key=lambda n: (nan0(scores[n][constraint]), sizes[n], n))
    return best, scores
