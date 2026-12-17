"""Hard-mode corruption generator, frozen before any variant result (docs/VARIANT_STUDY.md).

Each DB original gets one mutant per level (single = 1, double = 2, triple = 3 operations). The
operations stay inside the format's clean alphabet, so no injected symbol gives the row away:

- same-class substitution (digit for digit, lower for lower, upper for upper, any other
  character for another clean-alphabet character that is not alphanumeric),
- deletion, insertion of a clean-alphabet character, swap of two adjacent different characters,
- truncation of the last character.

The draw is seeded by the hash of (version, format, level, DB index), so it does not depend on
any dataset seed. A mutant equal to its original is redrawn.
"""

from __future__ import annotations

import hashlib
import random
from functools import cache

from ..data import LEVELS, load_mutations

HARD_VERSION = "hard-v1"
OPS = ("substitute", "delete", "insert", "swap", "truncate")
N_OPS = {"single": 1, "double": 2, "triple": 3}


def _cls(c: str) -> str:
    if c.isdigit():
        return "d"
    if c.isalpha():
        return "l" if c.islower() else "u"
    return "o"


def _apply(row: str, op: str, rng: random.Random, alphabet: list[str]) -> str:
    if not row:
        return rng.choice(alphabet)
    if op == "substitute":
        i = rng.randrange(len(row))
        pool = [c for c in alphabet if _cls(c) == _cls(row[i]) and c != row[i]]
        return row if not pool else row[:i] + rng.choice(pool) + row[i + 1:]
    if op == "delete":
        i = rng.randrange(len(row))
        return row[:i] + row[i + 1:]
    if op == "insert":
        i = rng.randrange(len(row) + 1)
        return row[:i] + rng.choice(alphabet) + row[i:]
    if op == "swap":
        idx = [i for i in range(len(row) - 1) if row[i] != row[i + 1]]
        if not idx:
            return row
        i = rng.choice(idx)
        return row[:i] + row[i + 1] + row[i] + row[i + 2:]
    if op == "truncate":
        return row[:-1]
    raise ValueError(op)


def mutate(original: str, fmt: str, level: str, index: int, alphabet: list[str]) -> str:
    key = f"{HARD_VERSION}|{fmt}|{level}|{index}".encode()
    rng = random.Random(int(hashlib.sha256(key).hexdigest(), 16))
    for _ in range(100):
        row = original
        for _ in range(N_OPS[level]):
            row = _apply(row, rng.choice(OPS), rng, alphabet)
        if row != original:
            return row
    raise RuntimeError(f"could not mutate {original!r}")


@cache
def hard_pairs(fmt: str, level: str) -> tuple[tuple[str, str], ...]:
    """(original, mutant) per DB row, index-aligned with `load_mutations(fmt, level)`."""
    originals = [o for o, _ in load_mutations(fmt, LEVELS[0])]
    alphabet = sorted(set("".join(originals)))
    return tuple((o, mutate(o, fmt, level, i, alphabet)) for i, o in enumerate(originals))
