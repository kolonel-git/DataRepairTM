"""Build mixed clean/corrupted datasets from the beta-Max artifact files."""

from __future__ import annotations

import random
import sqlite3
from dataclasses import dataclass
from pathlib import Path

ARTIFACT = Path(__file__).resolve().parents[2] / "data" / "betaMax-paper-Lisensed"
LEVELS = ("single", "double", "triple")


@dataclass(frozen=True)
class Dataset:
    """What a repairer sees (`rows`) plus the hidden ground truth."""

    fmt: str
    level: str
    rate: float
    seed: int
    rows: tuple[str, ...]
    clean: tuple[str, ...]
    ids: tuple[int, ...] = ()  # DB row index of each row's original; empty for legacy callers
    fold: str | None = None  # split fold the rows come from (splits.make_fold_dataset)

    @property
    def corrupted(self) -> tuple[bool, ...]:
        return tuple(r != c for r, c in zip(self.rows, self.clean))


def load_clean(fmt: str, root: Path = ARTIFACT) -> list[str]:
    """The 100 valid example strings for a format."""
    text = (root / "data" / "combined" / f"{fmt}.txt").read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line]


def load_mutations(fmt: str, level: str, root: Path = ARTIFACT) -> list[tuple[str, str]]:
    """(original, mutated) pairs from the artifact DB, trailing newlines stripped.

    Only the trailing newline is dropped: mutations can hit the newline position
    (a symbol replaces it), which shows up as an appended character.
    """
    table = "mutations_triple" if level == "triple" else "mutations"
    con = sqlite3.connect(root / "mutated_files" / f"{level}_{fmt}.db")
    try:
        rows = con.execute(
            f"SELECT original_text, mutated_text FROM {table} ORDER BY id"
        ).fetchall()
    finally:
        con.close()
    return [(o.rstrip("\n"), m.rstrip("\n")) for o, m in rows]


def make_dataset(fmt: str, level: str, rate: float, seed: int, root: Path = ARTIFACT) -> Dataset:
    """Mix clean and corrupted rows: a `rate` fraction of rows uses its mutated text."""
    if not 0.0 <= rate <= 1.0:
        raise ValueError(f"rate must be in [0, 1], got {rate}")
    if seed < 1:
        raise ValueError("seed must be >= 1 (TMU hangs on seed 0; keep one convention)")
    pairs = load_mutations(fmt, level, root)
    rng = random.Random(seed)
    k = round(rate * len(pairs))
    picked = set(rng.sample(range(len(pairs)), k))
    rows = tuple(m if i in picked else o for i, (o, m) in enumerate(pairs))
    clean = tuple(o for o, _ in pairs)
    return Dataset(fmt, level, rate, seed, rows, clean, tuple(range(len(pairs))))
