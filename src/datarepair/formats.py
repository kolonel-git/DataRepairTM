"""Per-format validity checks.

Python ports of the RE2 patterns in the beta-Max artifact (validators/validate_*.cpp).
Used for scoring only, never for training.
"""

from __future__ import annotations

import re

_PATTERNS = {
    "date": r"\d{4}-\d{2}-\d{2}",
    "time": r"\d{2}:\d{2}:\d{2}",
    "isbn": r"(?:\d[- ]?){9}[\dX]",
    "ipv4": r"(?:\d{1,3}\.){3}\d{1,3}",
    "ipv6": r"(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}",
    "url": (
        r"https?://(?:www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b"
        r"[-a-zA-Z0-9()@:%_\+.~#?&/=]*"
    ),
    "pathfile": r'[a-zA-Z]:\\(?:[^\\/:*?"<>|\r\n]+\\)*[^\\/:*?"<>|\r\n]*',
}

FORMATS = tuple(_PATTERNS)
# Formats that have mutation DBs in the artifact (pathfile does not).
MUTATED_FORMATS = ("date", "time", "isbn", "ipv4", "ipv6", "url")
FIXED_WIDTH = ("date", "time", "isbn")

_COMPILED = {name: re.compile(p, re.ASCII) for name, p in _PATTERNS.items()}


def is_valid(fmt: str, s: str) -> bool:
    """Full-match validity, ignoring surrounding whitespace like the C++ validators."""
    return _COMPILED[fmt].fullmatch(s.strip()) is not None
