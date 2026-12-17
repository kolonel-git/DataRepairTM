"""Label-free temperature calibration (docs/CALIBRATION_STUDY.md). No function here receives clean
rows: the fit sees a scorer's log-probabilities and the observed characters, damaged ones included.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

TAU_GRID = tuple(2.0 ** (j / 4) for j in range(-14, 9))  # 0.088 to 4
EPS_GRID = (0.0, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3)
VARIANTS = ("M0", "M1", "M2", "T0.5", "T0.25")  # T*: fixed sharpening, Stage 0 diagnostic only
_TIE = 1e-9


def apply(logp: np.ndarray, tau: float) -> np.ndarray:
    """log softmax of logp / tau, along the last axis."""
    v = logp / tau
    v = v - v.max(axis=-1, keepdims=True)
    return v - np.log(np.exp(v).sum(axis=-1, keepdims=True))


def head_with(head: Callable[[np.ndarray], np.ndarray], tau: float) -> Callable:
    """`head` followed by temperature tau. tau = 1 returns `head` itself (Phase 3 exactly)."""
    if tau == 1.0:
        return head
    return lambda v: apply(head(v), tau)


def _observed_logp(logp: np.ndarray, observed: np.ndarray, tau: float) -> np.ndarray:
    return apply(logp, tau)[np.arange(len(observed)), observed]


def fit_m1(logp: np.ndarray, observed: np.ndarray) -> tuple[float, float]:
    """(tau, 0): the temperature of highest likelihood for the observed characters.
    Ties go to the larger tau."""
    best, tau = -np.inf, 1.0
    for t in sorted(TAU_GRID, reverse=True):
        v = _observed_logp(logp, observed, t).sum()
        if v > best + _TIE:
            best, tau = v, t
    return tau, 0.0


def fit_m2(logp: np.ndarray, observed: np.ndarray, n_classes: int) -> tuple[float, float]:
    """(tau, eps) of highest likelihood under (1 - eps) P_tau + eps uniform.
    Ties go to the larger tau, then the smaller eps. Only tau is used afterwards."""
    best, tau, eps = -np.inf, 1.0, 0.0
    for t in sorted(TAU_GRID, reverse=True):
        p = np.exp(_observed_logp(logp, observed, t))
        for e in EPS_GRID:
            v = np.log(np.maximum((1.0 - e) * p + e / n_classes, 1e-300)).sum()
            if v > best + _TIE:
                best, tau, eps = v, t, e
    return tau, eps


def fit(variant: str, logp: np.ndarray, observed: np.ndarray, n_classes: int
        ) -> tuple[float, float]:
    """(tau, eps) of a variant in `VARIANTS`."""
    if variant == "M0":
        return 1.0, 0.0
    if variant == "M1":
        return fit_m1(logp, observed)
    if variant == "M2":
        return fit_m2(logp, observed, n_classes)
    return float(variant.removeprefix("T")), 0.0
