"""The two unused formats of the fresh-format scorer test (docs/FRESH_FORMAT_STUDY.md).

Each file is one original; there is no artifact DB for these formats, so the file content is the
ground truth. They are deliberately not part of `formats.MUTATED_FORMATS`: their split lives in
its own file and `splits/split_v1.json` stays as it is.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from ..data import ARTIFACT
from ..splits import SPLIT_VERSION, compute_split
from .hardmode import mutate

# format -> (directory under original_files, file name with the 1-based index)
FRESH_SOURCES = {
    "json_small": ("json_small_data", "{:04d}_small.json"),
    "tinyc": ("tinyc_data", "original_{}.c"),
}
FRESH_FORMATS = tuple(FRESH_SOURCES)
N_ORIGINALS = 100
FRESH_SPLIT_FILE = Path(__file__).resolve().parents[3] / "splits" / "split_fresh_v1.json"


@cache
def _originals(fmt: str) -> tuple[str, ...]:
    folder, pattern = FRESH_SOURCES[fmt]
    directory = ARTIFACT / "original_files" / folder
    names = [pattern.format(i) for i in range(1, N_ORIGINALS + 1)]
    found = sorted(p.name for p in directory.iterdir() if p.is_file())
    if found != sorted(names):
        raise ValueError(f"{directory}: expected files numbered 1-{N_ORIGINALS}")
    texts = tuple((directory / n).read_bytes().decode("utf-8") for n in names)
    if any("\r" in t for t in texts):  # a line-ending conversion would change the ground truth
        raise ValueError(f"{directory}: carriage return found")
    return texts


def load_originals(fmt: str) -> list[str]:
    """Originals in numeric file order, decoded as UTF-8 and not stripped."""
    return list(_originals(fmt))


def compute_fresh_split() -> dict[str, dict[str, str]]:
    return {fmt: compute_split(load_originals(fmt)) for fmt in FRESH_FORMATS}


def write_fresh_split(path: Path = FRESH_SPLIT_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": SPLIT_VERSION, "folds": compute_fresh_split()}
    path.write_text(json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                    encoding="utf-8")


@cache
def load_fresh_split(path: Path = FRESH_SPLIT_FILE) -> dict[str, dict[str, str]]:
    """The committed assignment, verified against a fresh computation."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload["version"] != SPLIT_VERSION:
        raise ValueError(f"split file version {payload['version']} != {SPLIT_VERSION}")
    if payload["folds"] != compute_fresh_split():
        raise ValueError("committed fresh split differs from the computed split")
    return payload["folds"]


@cache
def hard_pairs_from(fmt: str, level: str) -> tuple[tuple[str, str], ...]:
    """(original, mutant) per original, by the frozen hard-mode generator."""
    originals = _originals(fmt)
    alphabet = sorted(set("".join(originals)))
    return tuple((o, mutate(o, fmt, level, i, alphabet)) for i, o in enumerate(originals))


if __name__ == "__main__":
    write_fresh_split()
    for fmt, assign in load_fresh_split().items():
        folds = [assign[o] for o in load_originals(fmt)]
        print(fmt, {f: folds.count(f) for f in ("A", "B")})
