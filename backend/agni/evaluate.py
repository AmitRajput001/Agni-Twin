"""Benchmark: every scenario x evaluation seed, four detection variants.

Variants (each adds one layer):
  static      fixed thresholds on raw values (a plain alarm panel)
  rules       load-aware thresholds + sensor-health masking + evidence rules (no SOM, no triangle)
  triangle    rules + Fire Triangle Index severity raise
  full        triangle + SOM (early pattern alerts, unfamiliar-pattern alerts)

Evaluation seeds (1..N) are never used for SOM training (101+).
"""
from __future__ import annotations

import statistics as st

from .detect import Config, Pipeline, summarize
from .simulator import SCENARIOS, generate

VARIANTS = {
    "rules": Config(use_som=False, use_triangle=False),
    "triangle": Config(use_som=False, use_triangle=True),
    "full": Config(use_som=True, use_triangle=True),
}


def evaluate(soms, seeds=(1, 2, 3), progress=None) -> dict:
    rows = []
    total = len(SCENARIOS) * len(seeds)
    n = 0
    for sc in SCENARIOS:
        for seed in seeds:
            run = generate(sc.id, seed)
            per = {}
            for name, cfg in VARIANTS.items():
                per[name] = summarize(Pipeline(run, soms, cfg).run_all())
            base = per["full"]
            rows.append({"scenario": sc.id, "name": sc.name, "factor": sc.factor, "hazard": sc.hazard, "truth": sc.issue,
                         "seed": seed, "criticalTick": base["criticalTick"], "staticTick": base["staticTick"],
                         "staticHighTick": base["staticHighTick"],
                         "falseStatic": base["falseStatic"],
                         "variants": {k: {"tick": v["oursTick"], "highTick": v["oursHighTick"], "issue": v["firstIssue"], "correct": v["diagnosisCorrect"],
                                          "false": v["falseOurs"]} for k, v in per.items()}})
            n += 1
            if progress:
                progress(n / total)
    return {"rows": rows, "summary": _summary(rows), "seeds": list(seeds)}


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(st.mean(xs), 1) if xs else None


def _summary(rows):
    hz = [r for r in rows if r["hazard"]]
    non = [r for r in rows if not r["hazard"]]
    out = {"hazardRuns": len(hz), "nonHazardRuns": len(non), "methods": {}}

    def detect_delay(tick):
        return None if tick is None else tick - 20

    out["methods"]["static"] = {
        "label": "Static thresholds",
        "detected": sum(1 for r in hz if r["staticTick"] is not None),
        "meanDelay": _mean([detect_delay(r["staticTick"]) for r in hz]),
        "meanWarning": _mean([r["criticalTick"] - r["staticTick"] for r in hz
                              if r["staticTick"] is not None and r["criticalTick"] is not None]),
        "meanTimeToHigh": _mean([detect_delay(r["staticHighTick"]) for r in hz]),
        "falseAlarms": sum(r["falseStatic"] for r in non),
        "diagnosisAccuracy": None,
    }
    labels = {"rules": "Load-aware rules", "triangle": "+ Fire Triangle", "full": "+ SOM (AGNI-Twin)"}
    for k in VARIANTS:
        out["methods"][k] = {
            "label": labels[k],
            "detected": sum(1 for r in hz if r["variants"][k]["tick"] is not None),
            "meanDelay": _mean([detect_delay(r["variants"][k]["tick"]) for r in hz]),
            "meanWarning": _mean([r["criticalTick"] - r["variants"][k]["tick"] for r in hz
                                  if r["variants"][k]["tick"] is not None and r["criticalTick"] is not None]),
            "meanTimeToHigh": _mean([detect_delay(r["variants"][k]["highTick"]) for r in hz]),
            "falseAlarms": sum(r["variants"][k]["false"] for r in non) + sum(r["variants"][k]["false"] for r in hz),
            "diagnosisAccuracy": round(100 * sum(1 for r in rows if r["truth"] and r["variants"][k]["correct"])
                                       / max(1, sum(1 for r in rows if r["truth"])), 1),
        }
    out["methods"]["full"]["meanEarlierThanStatic"] = _mean(
        [r["staticTick"] - r["variants"]["full"]["tick"] for r in hz
         if r["staticTick"] is not None and r["variants"]["full"]["tick"] is not None])
    return out
