# AGNI-Twin: data-centre fire-safety digital twin (Semester-1 prototype)

AGNI-Twin is a digital twin of a simulated data centre. It watches 51 synthetic sensors in 6 zones and gives early
warning of every major fire cause. Detection combines:

- **load-aware limits**,
- a **Fire Triangle Index** (heat + fuel + ignition),
- one **Self-Organizing Map (SOM)** per zone.

Every alert explains what is wrong, where, the evidence, how fast it is getting worse, and what to do.

> **All data is synthetic and labelled SIMULATED.** The twin is advisory: it never controls, silences or resets
> certified fire detection or suppression.

---

## Run it (Windows, macOS or Linux)

You need only **Python 3.10+**, because the dashboard is already built (`frontend/dist`).

**Windows:** double-click `run.bat`, or in a terminal:

```
cd backend
python -m pip install -r requirements.txt
python -m uvicorn agni.main:app --port 8000
```

Open **http://localhost:8000**. API docs are at http://localhost:8000/docs.
On macOS/Linux you can use `./run.sh`.

First start: if `backend/model_cache/` is missing, the SOMs train automatically (about 5 seconds).

### Editing the dashboard (optional, needs Node.js 20+)

```
cd frontend
npm install
npm run dev        # http://localhost:5173, talks to the backend on port 8000
npm run build      # rebuilds frontend/dist, which the backend serves
```

### Tests

```
cd backend
python -m pip install pytest httpx
python -m pytest -q          # 22 tests: every fire cause detected and diagnosed, no false alarms, API
```

---

## The four screens

| Screen | What it shows |
|---|---|
| **Live** | One plain-English headline for the whole site, six room cards (status, fire-risk score, heat / fuel / spark bars, trend) and a "What happened" timeline |
| **Rooms** | One room in detail: what is wrong, why (measured vs should-be), forecast, what to do (Do now / Needs a manager's OK / Specialist only / Never by the twin), fire ingredients, pattern match, safety equipment, every sensor with a chart |
| **Pattern map** | The room's 12×12 self-organising map, where the room is now, its trail, how familiar the pattern is and which sensors push it |
| **Report card** | How four alarm designs compare over every drill (first warning, false alarms, right cause) |

Status words: **Normal → Watch → Warning → Danger**. Use **Run a drill** (top right) to start any scenario; the player bar at the bottom plays, pauses, rewinds and changes speed. The **?** button explains how the twin thinks.

## 5-minute presentation demo

1. **Run a drill → Normal day.** Everything stays green while the servers get busier.
2. **Run a drill → Lithium battery cell overheating.** Watch the Battery Room card turn Watch → Warning → Danger and the timeline fill in. The headline shows how many minutes earlier than a fixed-limit alarm the twin warned.
3. **Click the Battery Room card.** Show *why we think so*, the forecast and the grouped actions. Click a sensor to open its chart.
4. **Pattern map.** Show the ring moving out of the *normal* area into the battery-overheating area.
5. **Run a drill → Cleaning dust** (should NOT alarm): the twin says "Probably just dust". Then **Broken CO sensor**: reported as a broken sensor, not a fire.
6. **Report card.** 36/36 caught, first warning 13.2 vs 27.4 min, 0 vs 12 false alarms.

## The 12 fire causes covered

| # | Cause | Zone | Main sensors | Issue |
|---|---|---|---|---|
| 1 | Electrical hot spot (loose busbar joint) | Electrical room | joint temperature vs I²R model, ultrasonic, CO, smoke | E1 |
| 2 | Arcing from grid surges | Electrical room | supply voltage, ultrasonic | E2 |
| 3 | Li-ion thermal-runaway precursor | UPS room | cell temperature vs model, voltage spread, off-gas | B1 |
| 4 | VRLA hydrogen build-up | UPS room | H₂ (% vol), extract fan | B2 |
| 5 | Cooling failure / rack overheating | Cooling plant → Hall A | CRAH fan, rack inlet/outlet vs load model | C1 |
| 6 | Smouldering cable | Hall B | aspirating smoke detector, CO, particle size | S1 |
| 7 | Diesel leak near a hot generator | Generator yard | vapour % LEL, exhaust temperature | G1 |
| 8 | A2L refrigerant leak near a hot motor | Cooling plant | refrigerant ppm, motor temperature | R1 |
| 9 | Water leak near power | Hall B | leak tape, loop pressure | W1 |
| 10 | Humidity (monsoon condensation / static) | Hall A | relative humidity | H1 |
| 11 | Unpermitted hot work + stored combustibles | Hall B | hot-work detection, permit, combustible load | O1 |
| 12 | Fire protection impaired | UPS room | suppression cylinder pressure, gas-room door | P1 |

There are also five false-alarm checks:
- a normal day;
- dust from cleaning;
- a planned UPS discharge test;
- planned welding with a permit;
- a stuck CO sensor.

## How detection works

1. **Physics expectation.** Simple models say what each sensor should read now:
   - rack temperature from IT load;
   - cell temperature from charge current;
   - busbar temperature from current²;
   - exhaust temperature from whether the generator runs.
2. **Sensor health.** Frozen, impossible or unconfirmed-jump readings are masked and reported as sensor faults.
3. **Load-aware limits.** Load-dependent sensors are judged on *measured − expected*. Absolute Critical limits always
   apply. This sets the minimum severity.
4. **Fire triangle.** Every sensor is a Heat, Fuel or Ignition signal.
   - Two sides at Medium or above → High.
   - Three sides, or two at High → Critical.
   - One side alone never raises severity.
5. **SOM (MiniSom, 12×12 hexagonal, one per zone).** It is trained on standardised residuals from separate training
   seeds, and every neuron is labelled with the situation that trained it.
   - Weak deviations that together look like a known fault raise an early alert after 3 minutes.
   - A high quantisation error means an unfamiliar pattern.
6. **Diagnosis.** Evidence rules choose the issue type, and the SOM gives an independent second opinion.
7. **Forecast and actions.** A linear trend gives the minutes to the next limit. Suggested actions come in four groups:
   - Do now (safe to automate);
   - Needs a manager's OK;
   - Specialist only;
   - Never by the twin (certified fire systems).

   This prototype only displays actions; it executes none.

## Results (3 evaluation seeds × 17 scenarios; seeds never used for SOM training)

| Detector | Hazards detected | Mean min to first alarm | Mean min to High | Mean warning before Critical level | False alarms | Correct diagnosis |
|---|---|---|---|---|---|---|
| Static thresholds | 36/36 | 27.4 | 52.3 | 64.9 | 12 | n/a |
| Load-aware rules | 36/36 | 22.7 | 44.4 | 70.1 | 0 | 100 % |
| + Fire Triangle | 36/36 | 22.7 | 40.6 | 70.1 | 0 | 100 % |
| **+ SOM (AGNI-Twin)** | **36/36** | **13.2** | **40.6** | **80.4** | **0** | **100 %** |

How to read these results:
- Minutes are counted from when the fault starts.
- Each layer helps in a different way:
  - load-aware limits and sensor health remove the false alarms;
  - the triangle reaches High sooner;
  - the SOM gives the first alarm sooner.
- **Caveat:** the scenarios, thresholds and SOM training data all come from our own generator. These numbers show
  that the method works as designed. They are not a measurement on a real data centre.

## Project structure

```
backend/
  agni/model.py        zones, 51 sensors with limits and fire-triangle roles, issue taxonomy, actions
  agni/simulator.py    synthetic data generator + 17 labelled scenarios (CSV export)
  agni/features.py     levels, residual scaling, triangle scores
  agni/som.py          SOM training (MiniSom), neuron labelling, cache
  agni/detect.py       the detection pipeline (health, limits, triangle, SOM, diagnosis, forecast, alerts)
  agni/evaluate.py     benchmark of four detectors
  agni/runtime.py      live session: play / pause / step / replay
  agni/main.py         FastAPI API, also serves the dashboard
  tests/               pytest suite
  model_cache/         trained SOMs and the last evaluation (regenerated if deleted)
frontend/              React + TypeScript + Tailwind + Recharts dashboard (built copy in dist/)
```

## API (also at /docs)

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/meta` | zones, sensors, scenarios, issues |
| GET | `/api/state` | live state at the current minute |
| GET | `/api/story` | event timeline and per-room risk history up to now |
| POST | `/api/control` | `{action: play\|pause\|step\|seek\|speed\|end\|load, scenario, seed, tick, speed}` |
| GET | `/api/series?sensors=a,b` | history of selected sensors |
| GET | `/api/som/{zone}` | SOM map, labels, U-matrix, trail |
| GET | `/api/evaluation`, POST `/api/evaluation/run` | benchmark |
| GET | `/api/dataset/{scenario}.csv?seed=1` | labelled synthetic dataset |

## Limits, and the Semester-2 plan

**Current limits:**
- synthetic data only;
- 3-hour runs starting at 08:00;
- one fault at a time;
- illustrative thresholds;
- actions are not executed.

**Semester 2:**
- growing SOM and a Markov forecast of the SOM trajectory;
- 3D twin;
- live bow-tie of causes, barriers and consequences;
- cascade between zones;
- what-if ranking of actions;
- full-day and multi-fault scenarios;
- login and notifications.
