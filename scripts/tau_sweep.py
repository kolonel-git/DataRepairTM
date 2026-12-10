"""Sensitivity of the masked-position baselines to their flagging threshold.

This is a sensitivity analysis, not tuning: MASK_TAU stays at its a-priori value (0.02). Choosing
a threshold from these numbers would be tuning on scored rows, which the project forbids until a
held-out split exists (DECISIONS P-6).

Usage: PYTHONPATH=src python scripts/tau_sweep.py --out results/tau_sweep
"""

from __future__ import annotations

import argparse
from functools import partial
from pathlib import Path

from datarepair.baselines import masked_lr, masked_rf
from datarepair.runner import run_grid, summarise, write_csv

TAUS = (0.005, 0.01, 0.02, 0.05)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("results/tau_sweep"))
    ap.add_argument("--levels", nargs="+", default=["single", "triple"])
    ap.add_argument("--rates", nargs="+", type=float, default=[0.3])
    args = ap.parse_args()
    methods = {}
    for tau in TAUS:
        methods[f"masked_lr@{tau}"] = partial(masked_lr, tau=tau)
        methods[f"masked_rf@{tau}"] = partial(masked_rf, tau=tau)
    results = run_grid(methods, levels=args.levels, rates=args.rates)
    write_csv(results, args.out / "runs.csv")
    write_csv(summarise(results), args.out / "summary.csv")
    print(f"{len(results)} runs -> {args.out}")


if __name__ == "__main__":
    main()
