"""Scoring for detect / locate / repair. Pure Python, no dependencies."""

from __future__ import annotations

import difflib
from collections.abc import Sequence

from .data import Dataset
from .formats import is_valid


def edit_distance(a: str, b: str) -> int:
    """Levenshtein distance (insert, delete, substitute all cost 1)."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def edit_positions(corrupted: str, clean: str) -> set[int]:
    """Indices in `corrupted` that differ from `clean`.

    Replaced/inserted characters are marked at their own index. A deletion is marked at the
    character that now sits where the deleted one was (clamped to the last index). Alignment
    comes from difflib, which is not always the minimum edit script, so treat this as a
    well-defined convention rather than the unique truth.
    """
    if corrupted == clean or not corrupted:
        return set()
    out: set[int] = set()
    matcher = difflib.SequenceMatcher(None, clean, corrupted, autojunk=False)
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if j2 > j1:
            out.update(range(j1, j2))
        else:
            out.add(min(j1, len(corrupted) - 1))
    return out


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def evaluate(
    ds: Dataset,
    repaired: Sequence[str],
    flagged: Sequence[bool] | None = None,
    suspects: Sequence[set[int]] | None = None,
) -> dict[str, float]:
    """Score a repairer's output against ground truth.

    repaired: one output string per input row.
    flagged:  per-row detection verdict. Default: a row is flagged if it was changed.
    suspects: per-row set of suspected positions in the *input* row. Default: the positions
              where the repaired string differs from the input (see `edit_positions`).

    valid_rate counts all rows (do-nothing scores the clean fraction); valid_rate_corrupted
    counts only the corrupted rows and is the number comparable to validator-acceptance
    figures. row_accuracy is the fraction of all rows equal to the original: one net score
    that rewards repair and penalises damage.
    """
    n = len(ds.rows)
    if len(repaired) != n:
        raise ValueError(f"expected {n} repaired rows, got {len(repaired)}")
    truth = ds.corrupted
    if flagged is None:
        flagged = [rep != row for rep, row in zip(repaired, ds.rows)]
    if suspects is None:
        suspects = [edit_positions(row, rep) for row, rep in zip(ds.rows, repaired)]

    tp = sum(f and t for f, t in zip(flagged, truth))
    fp = sum(f and not t for f, t in zip(flagged, truth))
    fn = sum((not f) and t for f, t in zip(flagged, truth))
    dp, dr, df = _prf(tp, fp, fn)

    ptp = pfp = pfn = 0
    for row, clean, sus in zip(ds.rows, ds.clean, suspects):
        true_pos = edit_positions(row, clean)
        ptp += len(sus & true_pos)
        pfp += len(sus - true_pos)
        pfn += len(true_pos - sus)
    lp, lr, lf = _prf(ptp, pfp, pfn)

    bad = [i for i, t in enumerate(truth) if t]
    good = [i for i, t in enumerate(truth) if not t]
    nan = float("nan")
    exact = sum(repaired[i] == ds.clean[i] for i in bad) / len(bad) if bad else nan
    damage = sum(repaired[i] != ds.clean[i] for i in good) / len(good) if good else nan
    if bad:
        reduction = sum(
            edit_distance(ds.rows[i], ds.clean[i]) - edit_distance(repaired[i], ds.clean[i])
            for i in bad
        ) / len(bad)
    else:
        reduction = nan
    valid = sum(is_valid(ds.fmt, r) for r in repaired) / n
    valid_bad = sum(is_valid(ds.fmt, repaired[i]) for i in bad) / len(bad) if bad else nan
    row_acc = sum(rep == c for rep, c in zip(repaired, ds.clean)) / n

    return {
        "n_rows": n,
        "n_corrupted": len(bad),
        "detect_precision": dp,
        "detect_recall": dr,
        "detect_f1": df,
        "locate_precision": lp,
        "locate_recall": lr,
        "locate_f1": lf,
        "repair_exact": exact,
        "damage_rate": damage,
        "edit_dist_reduction": reduction,
        "valid_rate": valid,
        "valid_rate_corrupted": valid_bad,
        "row_accuracy": row_acc,
    }


def row_outcomes(
    ds: Dataset,
    repaired: Sequence[str],
    flagged: Sequence[bool] | None = None,
    suspects: Sequence[set[int]] | None = None,
) -> list[dict]:
    """Per-row records with the same defaults as `evaluate` (DECISIONS P-13).

    Each record carries the original string, which is the cluster key for paired statistics over
    distinct originals (`stats.py`). Aggregating these records with `pooled_scores` reproduces
    the counts behind `evaluate` (tested).
    """
    n = len(ds.rows)
    if len(repaired) != n:
        raise ValueError(f"expected {n} repaired rows, got {len(repaired)}")
    if flagged is None:
        flagged = [rep != row for rep, row in zip(repaired, ds.rows)]
    if suspects is None:
        suspects = [edit_positions(row, rep) for row, rep in zip(ds.rows, repaired)]
    ids = ds.ids or tuple(range(n))
    out = []
    for i in range(n):
        row, clean, rep = ds.rows[i], ds.clean[i], repaired[i]
        true_pos = edit_positions(row, clean)
        sus = suspects[i]
        out.append({
            "fmt": ds.fmt,
            "level": ds.level,
            "rate": ds.rate,
            "seed": ds.seed,
            "fold": ds.fold or "",
            "id": ids[i],
            "original": clean,
            "input": row,
            "output": rep,
            "corrupted": row != clean,
            "flagged": bool(flagged[i]),
            "correct": rep == clean,
            "loc_tp": len(sus & true_pos),
            "loc_fp": len(sus - true_pos),
            "loc_fn": len(true_pos - sus),
        })
    return out


def pooled_scores(records: Sequence[dict]) -> dict[str, float]:
    """Micro-averaged scores over any set of per-row records (pooled over datasets)."""
    tp = sum(r["flagged"] and r["corrupted"] for r in records)
    fp = sum(r["flagged"] and not r["corrupted"] for r in records)
    fn = sum((not r["flagged"]) and r["corrupted"] for r in records)
    _, _, df = _prf(tp, fp, fn)
    _, _, lf = _prf(sum(r["loc_tp"] for r in records), sum(r["loc_fp"] for r in records),
                    sum(r["loc_fn"] for r in records))
    bad = [r for r in records if r["corrupted"]]
    good = [r for r in records if not r["corrupted"]]
    nan = float("nan")
    return {
        "n_rows": len(records),
        "n_corrupted": len(bad),
        "detect_f1": df,
        "locate_f1": lf,
        "repair_exact": sum(r["correct"] for r in bad) / len(bad) if bad else nan,
        "damage_rate": sum(not r["correct"] for r in good) / len(good) if good else nan,
        "false_alarm_rate": fp / len(good) if good else nan,
    }
