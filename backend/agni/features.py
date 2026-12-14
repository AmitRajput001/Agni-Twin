"""Per-sensor arithmetic shared by detection, SOM training and evaluation."""
from __future__ import annotations

import math

import numpy as np

from .model import SENSORS, INF

N = len(SENSORS)


def _finite(x):
    return x is not None and math.isfinite(x)


def _scale(s) -> float:
    """Residual scale so that a feature value of 3 means 'at the Medium limit'."""
    if s.binary:
        return 0.25
    if s.resid:
        return s.resid[0] / 3
    if _finite(s.hi[0]):
        return max((s.hi[0] - s.base) / 3, 1e-6)
    if _finite(s.lo[0]):
        return max((s.base - s.lo[0]) / 3, 1e-6)
    return max(s.noise * 3, 1e-6)


SCALE = np.array([_scale(s) for s in SENSORS])


def level_static(s, v: float) -> int:
    """Plain fixed-threshold level from the raw value (what a simple alarm system does)."""
    lv = 0
    for i in range(3):
        if v >= s.hi[i]:
            lv = i + 1
        if v <= s.lo[i]:
            lv = max(lv, i + 1)
    return lv


def level_aware(s, v: float, e: float) -> int:
    """Load-aware level: residual limits for Medium/High on load-dependent sensors; absolute Critical always applies."""
    if not s.load_aware:
        return level_static(s, v)
    r = v - e
    lv = sum(1 for lim in s.resid if r >= lim)
    if v >= s.hi[2]:
        lv = 3
    return lv


def tracked(s, v: float, e: float) -> float:
    """The quantity whose limits define the level (residual for load-aware sensors)."""
    return v - e if s.load_aware else v


def thresholds_up(s) -> list[float]:
    return list(s.resid) if s.load_aware else [x for x in s.hi]


def score(s, v: float, e: float) -> float:
    """0..1: how far toward its Critical limit the sensor is (used for the fire triangle)."""
    if s.tri_scale:
        lo, hi = s.tri_scale
        return float(np.clip((v - lo) / (hi - lo), 0, 1))
    if s.binary:
        return 1.0 if (v > 0.5) != (s.base > 0.5) else 0.0
    if s.load_aware:
        return float(np.clip((v - e) / s.resid[2], 0, 1))
    out = 0.0
    if _finite(s.hi[2]):
        out = max(out, (v - s.base) / (s.hi[2] - s.base))
    elif _finite(s.hi[0]):
        out = max(out, (v - s.base) / (s.hi[0] - s.base) / 3)
    if _finite(s.lo[2]):
        out = max(out, (s.base - v) / (s.base - s.lo[2]))
    elif _finite(s.lo[0]):
        out = max(out, (s.base - v) / (s.base - s.lo[0]) / 3)
    return float(np.clip(out, 0, 1))


def feature_vector(actual: np.ndarray, expected: np.ndarray, idx: list[int], mask: np.ndarray | None = None) -> np.ndarray:
    """Standardised residuals for the given sensors; 3 = at the Medium limit; masked (faulty) channels -> 0."""
    f = (actual[idx] - expected[idx]) / SCALE[idx]
    if mask is not None:
        f = np.where(mask[idx], 0.0, f)
    return np.clip(f, -12, 12)


__all__ = ["INF", "SCALE", "level_static", "level_aware", "tracked", "thresholds_up", "score", "feature_vector"]
