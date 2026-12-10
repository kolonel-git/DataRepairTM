"""Detection-only probes. They are not baselines and never appear in a baseline table.

Each probe returns the rows unchanged and supplies only `flagged`, so its repair and
localisation scores are meaningless (localisation is N/A). Probes answer one question: how much
of a detection score can be explained by a simple rule?

- `probe_symbol*` use knowledge of the corruption generator (its five injected symbols). They
  measure the shortcut, and no learned method may use that knowledge.
- `probe_length` uses no generator knowledge: it flags rows whose length differs from the modal
  length.
- `probe_position_support` uses no generator knowledge: a row is flagged if any character is rare
  at its position among the other rows. It is the reference detector for symbol-free (Phase 4)
  corruption.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from .api import Repair

GENERATOR_SYMBOLS = frozenset("^!&$%")  # the DB mutation alphabet; generator knowledge
SUPPORT_TAU = 0.02  # fixed a priori, same value as the other thresholds in this project


def _modal_width(rows: Sequence[str]) -> int:
    return Counter(len(r) for r in rows).most_common(1)[0][0]


def probe_symbol(rows: Sequence[str]) -> Repair:
    """Flag rows that contain an injected symbol. Uses generator knowledge."""
    return Repair(list(rows), [bool(set(r) & GENERATOR_SYMBOLS) for r in rows])


def probe_length(rows: Sequence[str]) -> Repair:
    """Flag rows whose length differs from the modal length. No generator knowledge."""
    w = _modal_width(rows)
    return Repair(list(rows), [len(r) != w for r in rows])


def probe_symbol_or_length(rows: Sequence[str]) -> Repair:
    """Flag rows that contain an injected symbol or deviate in length. This is the full
    shortcut for the DB corruption: the template baselines' detection equals it exactly."""
    w = _modal_width(rows)
    return Repair(list(rows), [bool(set(r) & GENERATOR_SYMBOLS) or len(r) != w for r in rows])


def probe_position_support(rows: Sequence[str], tau: float = SUPPORT_TAU) -> Repair:
    """Per-position exact-character support, leave-one-out.

    Among rows of the modal width, the support of character c at position i is the fraction of
    the *other* modal-width rows that have c at i. A modal-width row is flagged if any of its
    characters has support below `tau`. Rows of any other width are flagged (length deviation).
    """
    w = _modal_width(rows)
    pool = [r for r in rows if len(r) == w]
    counts = [Counter(r[i] for r in pool) for i in range(w)]
    others = len(pool) - 1
    flagged = []
    for r in rows:
        if len(r) != w:
            flagged.append(True)
        elif others <= 0:
            flagged.append(False)
        else:
            flagged.append(any((counts[i][c] - 1) / others < tau for i, c in enumerate(r)))
    return Repair(list(rows), flagged)


PROBES = {
    "probe_symbol": probe_symbol,
    "probe_length": probe_length,
    "probe_symbol_or_length": probe_symbol_or_length,
    "probe_position_support": probe_position_support,
}
