"""Synthetic data-centre sensor generator with labelled fault injection.

One tick = one simulated minute. Every run starts at 08:00 on a summer day (outdoor temperature follows a
daily curve) and lasts 180 minutes by default; a fault starts at minute 20 and develops over its ramp.

For every tick and sensor the generator returns
  * expected: what the sensor should read for the current IT load, charge current, generator state (the
    "physics" part: simple, explainable models),
  * actual: expected + measurement noise + the scenario's effect,
  * the ground-truth fault progress p (0 = not started, 1 = fully developed).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from .model import SENSORS, SENSOR

IDX = {s.id: i for i, s in enumerate(SENSORS)}
TICKS = 180
ONSET = 20
START_HOUR = 8.0


@dataclass
class Scenario:
    id: str
    name: str
    factor: str
    zones: tuple                       # zones where the fault shows up (ground truth)
    issue: str | None                  # expected diagnosis; None for non-hazard runs
    hazard: bool                       # a real hazard (False = normal / nuisance / test / sensor fault)
    ramp: int                          # minutes from onset to fully developed
    description: str
    shape: float = 1.0                 # p = progress ** shape (accelerating faults > 1)
    effect: Callable = field(default=lambda a, c, p, k, rng: None, repr=False)


# ------------------------------------------------------------------ physics: expected values

def expected_values(ctx: dict) -> np.ndarray:
    L, To = ctx["load"], ctx["outdoor"]
    e = np.array([s.base for s in SENSORS], dtype=float)

    def put(k, v):
        e[IDX[k]] = v

    for z in ("HA", "HB"):
        inlet = 18 + 2.5 * L
        put(f"{z}.inlet_temp", inlet)
        put(f"{z}.outlet_temp", inlet + 12 * L)
        put(f"{z}.pdu_current", 8 + 18 * L)
        put(f"{z}.rh_pct", 45 + 0.15 * (To - 32))
    I_ups = ctx["ups_current"]
    room_ups = 23 + 0.01 * abs(I_ups)
    put("UPS.room_temp", room_ups)
    put("UPS.cell_temp", room_ups + 0.4 + 0.025 * abs(I_ups))     # lumped thermal: I²R heating ~ linear here
    put("UPS.cell_vspread", 15 + 0.03 * abs(I_ups))
    put("UPS.h2_pct", 0.05 + (0.04 if I_ups > 50 else 0.0))
    put("UPS.ups_current", I_ups)
    put("UPS.maintenance", ctx["maintenance"])
    I_bus = 1800 * L
    put("ELEC.busbar_current", I_bus)
    put("ELEC.joint_temp", 26 + 35 * (I_bus / 1600) ** 2)         # Joule heating: ΔT ∝ I²
    put("ELEC.room_temp", 25 + 2 * L)
    put("ELEC.grid_ok", ctx["grid_ok"])
    put("COOL.motor_temp", 55 + 10 * L)
    put("COOL.room_temp", 26 + 0.2 * (To - 30) + 3 * L)
    put("GEN.running", ctx["gen_running"])
    put("GEN.exhaust_temp", 430.0 if ctx["gen_running"] else To + 5)
    put("GEN.fuel_level", ctx["fuel_level"])
    put("HB.hot_work_permit", ctx["permit"])
    return e


def _context(t: int, rng: np.random.Generator, state: dict) -> dict:
    hour = START_HOUR + t / 60
    # IT load: daily cycle (peak mid-afternoon) plus a slow random walk
    state["walk"] = 0.97 * state["walk"] + rng.normal(0, 0.006)
    load = 0.6 + 0.18 * math.sin(2 * math.pi * (hour - 9) / 24) + state["walk"] + state["load_offset"]
    outdoor = 32 + 7 * math.sin(2 * math.pi * (hour - 9) / 24) + state["climate"]
    return {"t": t, "hour": hour, "load": float(np.clip(load, 0.3, 0.95)), "outdoor": outdoor, "ups_current": 20.0,
            "maintenance": 0.0, "grid_ok": 1.0, "gen_running": 0.0, "permit": 0.0, "fuel_level": state["fuel"]}


# ------------------------------------------------------------------ scenario effects
# Each effect receives: a (actual values, modified in place), ctx (context, may be modified BEFORE expected values
# are computed when the scenario changes operating state), p (progress 0..1), k (minutes since onset), rng.

def _add(a, key, v):
    a[IDX[key]] += v


def _set(a, key, v):
    a[IDX[key]] = v


def _late(p, start):
    """0 until p reaches `start`, then rises to 1 at p = 1."""
    return max(0.0, (p - start) / (1 - start))


def eff_elec_hotspot(a, c, p, k, rng):
    _add(a, "ELEC.joint_temp", 42 * p)
    _add(a, "ELEC.ultrasonic_db", 14 * p ** 2)
    late = _late(p, 0.7)
    _add(a, "ELEC.co_ppm", 40 * late ** 1.5)
    _add(a, "ELEC.asd_obscuration", 0.24 * late ** 1.5)
    _add(a, "ELEC.room_temp", 2.5 * p)


def eff_grid_surge(a, c, p, k, rng):
    if rng.random() < 0.15 + 0.5 * p:
        _add(a, "ELEC.supply_voltage", rng.uniform(25, 40 + 35 * p))
    _add(a, "ELEC.ultrasonic_db", 34 * p + rng.normal(0, 2 * p))
    _add(a, "ELEC.joint_temp", 10 * p)
    late = _late(p, 0.75)
    _add(a, "ELEC.co_ppm", 30 * late)
    _add(a, "ELEC.asd_obscuration", 0.2 * late ** 1.5)


def eff_liion(a, c, p, k, rng):
    _add(a, "UPS.cell_temp", 15 * p)
    _add(a, "UPS.cell_vspread", 170 * p ** 1.3)
    _add(a, "UPS.offgas_ppm", 130 * p ** 1.5)
    late = _late(p, 0.75)
    _add(a, "UPS.asd_obscuration", 0.25 * late ** 1.5)
    _add(a, "UPS.co_ppm", 35 * late ** 1.5)
    _add(a, "UPS.room_temp", 3 * p ** 2)


def ctx_vrla(c, k):
    if k >= 0:
        c["ups_current"] = 80.0                      # boost charge after an outage


def eff_vrla(a, c, p, k, rng):
    _set(a, "UPS.extract_fan", 0.0)
    _add(a, "UPS.h2_pct", 2.4 * p)


def eff_crah(a, c, p, k, rng):
    _set(a, "COOL.crah_fan", max(0.0, 75 * (1 - k / 4)) + rng.normal(0, 0.3) * (k < 4))
    _add(a, "HA.inlet_temp", 13 * p)
    _add(a, "HA.outlet_temp", 13 * p)
    _add(a, "HA.pdu_current", 1.5 * p)               # server fans speed up


def eff_smoulder(a, c, p, k, rng):
    _add(a, "HB.asd_obscuration", 0.26 * p)
    _add(a, "HB.co_ppm", 55 * p ** 1.2)
    _add(a, "HB.particle_large", -0.06 * p)          # smoke is fine particles
    _add(a, "HB.outlet_temp", 1.0 * p)


def ctx_fuel(c, k):
    if k >= -10:                                     # grid outage starts 10 minutes before the leak
        c["grid_ok"] = 0.0
        c["gen_running"] = 1.0


def eff_fuel(a, c, p, k, rng):
    _add(a, "GEN.fuel_vapour", 26 * p)
    _add(a, "GEN.fuel_level", -6 * p)


def eff_refrigerant(a, c, p, k, rng):
    _add(a, "COOL.refrigerant_ppm", 32000 * p ** 1.4)
    _add(a, "COOL.motor_temp", 28 * p)
    _add(a, "COOL.chw_supply", 3.2 * p)


def eff_water(a, c, p, k, rng):
    _add(a, "HB.loop_pressure", -1.3 * p)
    _set(a, "HB.leak_tape", 1.0 if p > 0.2 else 0.0)
    _add(a, "HB.rh_pct", 9 * p)


def eff_humidity(a, c, p, k, rng):
    _add(a, "HA.rh_pct", 44 * p)


def eff_hot_work(a, c, p, k, rng):
    if p > 0.05:
        _set(a, "HB.hot_work", 1.0)
    _add(a, "HB.combustible_load", 72 * min(1.0, p * 1.6))
    _add(a, "HB.co_ppm", 14 * p ** 1.5)
    _add(a, "HB.asd_obscuration", 0.07 * p ** 1.5)


def ctx_permitted(c, k):
    if 0 <= k < 70:
        c["permit"] = 1.0


def eff_permitted(a, c, p, k, rng):
    if 0 <= k < 70:
        _set(a, "HB.hot_work", 1.0)
        _add(a, "HB.co_ppm", 2.0)
        _add(a, "HB.asd_obscuration", 0.012)


def eff_protection(a, c, p, k, rng):
    _add(a, "UPS.suppression_pressure", -23 * p)
    if p > 0.3:
        _set(a, "UPS.gas_room_door", 1.0)


def eff_dust(a, c, p, k, rng):
    bump = min(1.0, k / 25) if k < 70 else max(0.0, 1 - (k - 70) / 25)
    _add(a, "HA.asd_obscuration", 0.15 * bump)
    _add(a, "HA.particle_large", 0.55 * bump)


def ctx_battery_test(c, k):
    if 0 <= k < 60:
        c["maintenance"] = 1.0
        c["ups_current"] = 420.0


def eff_stuck(a, c, p, k, rng):
    _set(a, "HA.co_ppm", 60.0)                       # sensor fails high and freezes


def eff_none(a, c, p, k, rng):
    pass


SCENARIOS = [
    Scenario("ELEC_HOTSPOT", "Loose busbar joint heating up", "Electrical hot spots", ("ELEC",), "E1", True, 140,
             "A busbar joint's resistance grows; it heats at constant load, then starts to emit ultrasound and finally smoke.",
             shape=1.5, effect=eff_elec_hotspot),
    Scenario("GRID_SURGE", "Grid surges causing arcing", "Arcing & grid surges", ("ELEC",), "E2", True, 110,
             "Repeated voltage surges damage insulation in the switchboard; arcing grows until it produces smoke.",
             shape=1.3, effect=eff_grid_surge),
    Scenario("LIION_RUNAWAY", "Li-ion cell heading to thermal runaway", "Li-ion UPS batteries", ("UPS",), "B1", True, 120,
             "One cell in Li-ion cabinet 2 degrades: temperature and voltage spread drift, electrolyte off-gas appears, then smoke.",
             shape=1.6, effect=eff_liion),
    Scenario("VRLA_H2", "Hydrogen build-up in the battery room", "VRLA hydrogen", ("UPS",), "B2", True, 130,
             "After an outage the VRLA bank boost-charges while the extract fan has failed; hydrogen accumulates.",
             effect=eff_vrla),
    Scenario("CRAH_FAIL", "CRAH-A cooling failure", "Cooling failure", ("HA", "COOL"), "C1", True, 70,
             "The CRAH-A fan wall trips; hall A rack inlet and outlet temperatures climb.", effect=eff_crah),
    Scenario("CABLE_SMOULDER", "Smouldering cable under the raised floor", "Smouldering cables", ("HB",), "S1", True, 130,
             "An overloaded cable's insulation pyrolyses under hall B's floor: fine smoke and CO rise with little heat.",
             shape=1.4, effect=eff_smoulder),
    Scenario("FUEL_LEAK", "Diesel leak during a grid outage", "Generator & fuel", ("GEN",), "G1", True, 100,
             "The grid fails, the generator starts, and a cracked fuel line leaks vapour next to the hot exhaust.",
             shape=1.3, effect=eff_fuel),
    Scenario("REFRIGERANT_LEAK", "A2L refrigerant leak near a hot motor", "Refrigerant (A2L)", ("COOL",), "R1", True, 120,
             "A flare joint leaks mildly flammable refrigerant while the compressor motor overheats.", shape=1.3,
             effect=eff_refrigerant),
    Scenario("WATER_LEAK", "Chilled-water leak next to a PDU row", "Water near power", ("HB",), "W1", True, 70,
             "A loop fitting fails under hall B's floor; water spreads toward the PDU row.", effect=eff_water),
    Scenario("HUMIDITY", "Monsoon humidity — condensation risk", "Humidity", ("HA",), "H1", True, 140,
             "Humid monsoon air enters through a faulty economiser; relative humidity climbs toward condensation.",
             effect=eff_humidity),
    Scenario("HOT_WORK", "Welding without a permit near stored cardboard", "Human & operations", ("HB",), "O1", True, 90,
             "A contractor starts welding in hall B without a hot-work permit; packaging is stacked nearby.",
             effect=eff_hot_work),
    Scenario("PROTECTION", "Suppression agent leaking, door wedged open", "Protection readiness", ("UPS",), "P1", True, 150,
             "The UPS room's gas cylinder slowly loses pressure and the gas-protected door is wedged open.",
             effect=eff_protection),
    # ---- non-hazard runs: the twin should stay quiet or explain them correctly
    Scenario("NUISANCE_DUST", "Dust from floor-tile cleaning (nuisance)", "Nuisance check", ("HA",), "N1", False, 30,
             "Cleaners lift floor tiles in hall A: the smoke detector sees dust. No heat, no CO, large particles.",
             effect=eff_dust),
    Scenario("BATTERY_TEST", "Planned UPS discharge test", "Nuisance check", ("UPS",), None, False, 60,
             "A scheduled discharge test heats the cells exactly as the battery model expects.", effect=eff_none),
    Scenario("PERMITTED_HOT_WORK", "Planned welding with a permit", "Nuisance check", ("HB",), None, False, 70,
             "Planned pipe work in hall B with a hot-work permit and fire watch.", effect=eff_permitted),
    Scenario("STUCK_SENSOR", "CO sensor fails high", "Sensor health check", ("HA",), "F1", False, 1,
             "A CO sensor in hall A fails: it jumps to 60 ppm and freezes. Nothing else changes.", effect=eff_stuck),
    Scenario("NORMAL", "Normal operating day", "Baseline", (), None, False, 1,
             "Ordinary operation: IT load follows its daily cycle. Nothing is wrong.", effect=eff_none),
]
# Plain-language titles and stories shown in the dashboard's drill list.
_TEXT = {
    "ELEC_HOTSPOT": ("Loose power joint getting hot", "A bolted joint on the main power bar works loose. It heats up a little more every minute, then starts to crackle and finally smoke."),
    "GRID_SURGE": ("Power surges causing sparks", "The city supply keeps surging. Each surge weakens the switchboard insulation until small sparks appear and turn into smoke."),
    "LIION_RUNAWAY": ("Lithium battery cell overheating", "One cell in Li-ion cabinet 2 is damaged. It slowly gets hotter than it should, its voltage drifts, it leaks gas, then smokes."),
    "VRLA_H2": ("Hydrogen collecting in the battery room", "After a power cut the lead-acid batteries fast-charge while the exhaust fan is broken, so hydrogen gas builds up."),
    "CRAH_FAIL": ("Air-cooling unit stops", "The CRAH-A fans trip. Server Hall 1 loses its cold air and the racks get hotter and hotter."),
    "CABLE_SMOULDER": ("Cable smouldering under the floor", "An overloaded cable under Server Hall 2 starts to char: fine smoke and carbon monoxide rise with very little heat."),
    "FUEL_LEAK": ("Diesel leak while the generator runs", "The grid fails, the generator starts, and a cracked fuel pipe leaks vapour next to the hot exhaust."),
    "REFRIGERANT_LEAK": ("Cooling gas leaking near a hot motor", "A pipe joint leaks slightly flammable cooling gas while the compressor motor runs hot."),
    "WATER_LEAK": ("Water leak next to power units", "A chilled-water pipe fitting fails under Server Hall 2 and water spreads toward the power units."),
    "HUMIDITY": ("Monsoon air making the hall damp", "Humid monsoon air gets in through a faulty damper and Server Hall 1 slowly becomes damp enough for water drops."),
    "HOT_WORK": ("Welding without a permit", "A contractor starts welding in Server Hall 2 without a permit, next to stacked cardboard boxes."),
    "PROTECTION": ("Fire-gas cylinder leaking, door left open", "The Battery Room's fire-gas cylinder slowly loses pressure and its sealed door is propped open."),
    "NUISANCE_DUST": ("Cleaning dust (should NOT alarm)", "Cleaners lift floor tiles in Server Hall 1. The smoke sensor sees dust, but there is no heat and no carbon monoxide."),
    "BATTERY_TEST": ("Planned battery test (should NOT alarm)", "Engineers drain the batteries on purpose. Cells warm up exactly as expected."),
    "PERMITTED_HOT_WORK": ("Welding with a permit (should NOT alarm)", "Planned pipe welding in Server Hall 2 with a permit and a fire watch."),
    "STUCK_SENSOR": ("Broken CO sensor (should NOT alarm)", "A carbon-monoxide sensor in Server Hall 1 breaks: it jumps to 60 ppm and freezes. Nothing else changes."),
    "NORMAL": ("Normal day", "Nothing is wrong. Servers get busier during the morning, as usual."),
}
for _s in SCENARIOS:
    _s.name, _s.description = _TEXT[_s.id]

SCENARIO = {s.id: s for s in SCENARIOS}
CTX_HOOKS = {"VRLA_H2": ctx_vrla, "FUEL_LEAK": ctx_fuel, "PERMITTED_HOT_WORK": ctx_permitted, "BATTERY_TEST": ctx_battery_test}


@dataclass
class Run:
    scenario: Scenario
    seed: int
    actual: np.ndarray            # (T, S)
    expected: np.ndarray          # (T, S)
    progress: np.ndarray          # (T,)
    hours: np.ndarray             # (T,) clock time in hours
    load: np.ndarray              # (T,)


def generate(scenario_id: str, seed: int = 1, ticks: int = TICKS) -> Run:
    sc = SCENARIO[scenario_id]
    rng = np.random.default_rng(seed)
    state = {"walk": 0.0, "load_offset": rng.uniform(-0.08, 0.08), "climate": rng.uniform(-3, 3),
             "fuel": rng.uniform(80, 95)}
    noise = np.array([s.noise for s in SENSORS])
    lo = np.array([s.phys[0] for s in SENSORS])
    hi = np.array([s.phys[1] for s in SENSORS])
    binary = np.array([s.binary for s in SENSORS])
    A = np.zeros((ticks, len(SENSORS)))
    E = np.zeros_like(A)
    P = np.zeros(ticks)
    H = np.zeros(ticks)
    LD = np.zeros(ticks)
    hook = CTX_HOOKS.get(sc.id)
    for t in range(ticks):
        c = _context(t, rng, state)
        k = t - ONSET
        if hook:
            hook(c, k)
        e = expected_values(c)
        a = e + rng.normal(0, 1, len(SENSORS)) * noise
        a[binary] = e[binary]
        p = 0.0 if k < 0 else min(1.0, (k + 1) / sc.ramp) ** sc.shape
        if k >= 0:
            sc.effect(a, c, p, k, rng)
        A[t] = np.clip(a, lo, hi)
        E[t] = e
        P[t] = p
        H[t] = c["hour"]
        LD[t] = c["load"]
    return Run(sc, seed, A, E, P, H, LD)


def to_csv(run: Run) -> str:
    cols = ["minute", "clock", "it_load", "fault_progress", "fault_label"]
    cols += [s.id for s in SENSORS] + [f"{s.id}__expected" for s in SENSORS]
    lines = [",".join(cols)]
    for t in range(len(run.progress)):
        h = run.hours[t]
        label = run.scenario.id if run.progress[t] > 0 else "NORMAL"
        row = [str(t), f"{int(h):02d}:{int(round((h % 1) * 60)) % 60:02d}", f"{run.load[t]:.3f}", f"{run.progress[t]:.3f}", label]
        row += [f"{v:.4g}" for v in run.actual[t]] + [f"{v:.4g}" for v in run.expected[t]]
        lines.append(",".join(row))
    return "\n".join(lines) + "\n"
