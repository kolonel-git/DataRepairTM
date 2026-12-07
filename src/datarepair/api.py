"""Interface shared by the runner and the repair methods."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence


@dataclass(frozen=True)
class Repair:
    """Output of a method. `flagged` and `suspects` default to what changed (see evaluate)."""

    repaired: Sequence[str]
    flagged: Sequence[bool] | None = None
    suspects: Sequence[set[int]] | None = None


Method = Callable[[Sequence[str]], Repair]
