"""Run with:  python -m pytest -q   (from the backend folder)."""
import numpy as np
import pytest

from agni.detect import Pipeline, summarize
from agni.simulator import SCENARIOS, generate, to_csv
from agni.som import load_or_train


@pytest.fixture(scope="module")
def soms():
    return load_or_train()


def test_generator_is_deterministic_and_labelled():
    a, b = generate("LIION_RUNAWAY", 3), generate("LIION_RUNAWAY", 3)
    assert np.array_equal(a.actual, b.actual)
    assert a.progress[19] == 0 and a.progress[-1] == 1
    assert to_csv(a).count("\n") == len(a.progress) + 1


@pytest.mark.parametrize("sc", [s for s in SCENARIOS if s.hazard], ids=lambda s: s.id)
def test_every_fire_cause_is_detected_and_diagnosed(sc, soms):
    m = summarize(Pipeline(generate(sc.id, 7), soms).run_all())
    assert m["oursTick"] is not None, "hazard not detected"
    assert m["diagnosisCorrect"], f"wrong diagnosis: {m['firstIssue']}"
    assert m["falseOurs"] == 0


@pytest.mark.parametrize("sid", ["NORMAL", "BATTERY_TEST", "PERMITTED_HOT_WORK", "NUISANCE_DUST", "STUCK_SENSOR"])
def test_no_false_alarm_on_checks(sid, soms):
    p = Pipeline(generate(sid, 7), soms).run_all()
    assert summarize(p)["falseOurs"] == 0
    assert max(max(x["alarm"].values()) for x in p.ticks) == 0


def test_stuck_sensor_is_reported_as_sensor_fault(soms):
    p = Pipeline(generate("STUCK_SENSOR", 7), soms).run_all()
    assert any(a.issue == "F1" for a in p.alerts.values())


def test_dust_is_explained_as_nuisance(soms):
    p = Pipeline(generate("NUISANCE_DUST", 7), soms).run_all()
    assert any(a.issue == "N1" for a in p.alerts.values())


def test_som_warns_before_static_threshold_on_slow_faults(soms):
    for sid in ("ELEC_HOTSPOT", "CABLE_SMOULDER", "HUMIDITY"):
        m = summarize(Pipeline(generate(sid, 8), soms).run_all())
        assert m["oursTick"] < m["staticTick"], sid
