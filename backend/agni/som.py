"""Self-Organizing Maps, one per zone.

Each zone's SOM is trained on standardised physics residuals (measured - expected) of that zone's sensors, from
synthetic runs that do NOT include the seeds used for evaluation or the live demo by default (training seeds 101+).
After training, every neuron gets a label by majority vote of the training samples it wins ("normal", "B1", ...).
Live, a sample's best-matching unit (BMU) gives
  * the pattern it resembles (the neuron's label),
  * the quantisation error (QE): how far the sample is from anything seen in training. A high QE means
    "unfamiliar pattern".
"""
from __future__ import annotations

import pickle
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from minisom import MiniSom

from .features import feature_vector
from .model import SOM_SENSORS, ZONE_IDS
from .simulator import IDX, SCENARIOS, generate

GRID = 12
TRAIN_SEEDS = range(101, 106)
NORMAL_EXTRA_SEEDS = range(106, 121)
CACHE = Path(__file__).resolve().parent.parent / "model_cache" / "som_v2.pkl"


@dataclass
class ZoneSom:
    zone: str
    sensor_ids: list
    weights: np.ndarray          # (GRID, GRID, D)
    labels: list                 # GRID x GRID: label or None (never won enough samples)
    hits: np.ndarray             # (GRID, GRID)
    umatrix: np.ndarray          # (GRID, GRID)
    qe_threshold: float
    normal_qe_p99: float

    def idx(self):
        return [IDX[s] for s in self.sensor_ids]

    def bmu(self, x: np.ndarray):
        d = np.linalg.norm(self.weights - x, axis=2)
        i, j = np.unravel_index(np.argmin(d), d.shape)
        return int(i), int(j), float(d[i, j])


def sample_label(sc, zone: str, p: float, k: int) -> str:
    if sc.issue is None or zone not in sc.zones or sc.id == "STUCK_SENSOR":
        return "normal"
    if sc.id == "NUISANCE_DUST":
        return "N1" if 8 <= k < 90 else "normal"
    return sc.issue if p >= 0.06 else "normal"


def _dataset():
    data = {z: ([], []) for z in ZONE_IDS}
    runs = [(sc, s) for sc in SCENARIOS if sc.id != "STUCK_SENSOR" for s in TRAIN_SEEDS]
    runs += [(next(sc for sc in SCENARIOS if sc.id == "NORMAL"), s) for s in NORMAL_EXTRA_SEEDS]
    for sc, seed in runs:
        r = generate(sc.id, seed)
        for z in ZONE_IDS:
            idx = [IDX[s.id] for s in SOM_SENSORS[z]]
            X, Y = data[z]
            for t in range(len(r.progress)):
                X.append(feature_vector(r.actual[t], r.expected[t], idx))
                Y.append(sample_label(sc, z, r.progress[t], t - 20))
    return {z: (np.array(X), Y) for z, (X, Y) in data.items()}


def train(seed: int = 7) -> dict:
    out = {}
    for z, (X, Y) in _dataset().items():
        som = MiniSom(GRID, GRID, X.shape[1], sigma=2.0, learning_rate=0.5, neighborhood_function="gaussian",
                      topology="hexagonal", random_seed=seed)
        som.pca_weights_init(X)
        som.train(X, 20000, random_order=True)
        W = som.get_weights().copy()
        votes = [[Counter() for _ in range(GRID)] for _ in range(GRID)]
        hits = np.zeros((GRID, GRID))
        qe_normal = []
        for x, y in zip(X, Y):
            d = np.linalg.norm(W - x, axis=2)
            i, j = np.unravel_index(np.argmin(d), d.shape)
            votes[i][j][y] += 1
            hits[i, j] += 1
            if y == "normal":
                qe_normal.append(d[i, j])
        labels = [[(v.most_common(1)[0][0] if sum(v.values()) >= 3 else None) for v in row] for row in votes]
        p99 = float(np.percentile(qe_normal, 99))
        out[z] = ZoneSom(z, [s.id for s in SOM_SENSORS[z]], W, labels, hits, som.distance_map(), max(p99 * 2.0, 1.0), p99)
    return out


def load_or_train() -> dict:
    if CACHE.exists():
        try:
            with open(CACHE, "rb") as f:
                return pickle.load(f)
        except Exception:  # noqa: BLE001 - stale cache from another version: retrain
            pass
    soms = train()
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with open(CACHE, "wb") as f:
        pickle.dump(soms, f)
    return soms
