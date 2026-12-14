"""AGNI-Twin API (FastAPI). Also serves the built dashboard from ../frontend/dist when present."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .evaluate import evaluate
from .model import FIRE_FACTORS, ISSUES, LEVELS, SENSORS, ZONES
from .runtime import SPEEDS, Session
from .simulator import SCENARIOS, SCENARIO, generate, to_csv
from .som import load_or_train

app = FastAPI(title="AGNI-Twin API", version="0.1.0",
              description="Data-centre fire-safety digital twin (simulated data): live state, alerts, SOM and evaluation.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SOMS = load_or_train()
SESSION = Session(SOMS)
EVAL = {"status": "idle", "progress": 0.0, "result": None}
EVAL_CACHE = Path(__file__).resolve().parent.parent / "model_cache" / "evaluation_v4.json"


def _run_eval():
    EVAL.update(status="running", progress=0.0)
    try:
        res = evaluate(SOMS, progress=lambda p: EVAL.update(progress=round(p, 3)))
        EVAL.update(status="done", result=res, progress=1.0)
        EVAL_CACHE.write_text(json.dumps(res))
    except Exception as e:  # noqa: BLE001
        EVAL.update(status="error", error=str(e))


if EVAL_CACHE.exists():
    EVAL.update(status="done", result=json.loads(EVAL_CACHE.read_text()), progress=1.0)


@app.get("/api/meta")
def meta():
    return {
        "zones": [z.__dict__ for z in ZONES],
        "levels": LEVELS,
        "speeds": SPEEDS,
        "sensors": [{"id": s.id, "zone": s.zone, "name": s.name, "unit": s.unit, "role": s.role, "group": s.group,
                     "hi": [x if x != float("inf") else None for x in s.hi],
                     "lo": [x if x != float("-inf") else None for x in s.lo],
                     "resid": list(s.resid) if s.resid else None, "binary": s.binary, "loadAware": s.load_aware,
                     "description": s.description} for s in SENSORS],
        "scenarios": [{"id": s.id, "name": s.name, "factor": s.factor, "zones": list(s.zones), "issue": s.issue,
                       "hazard": s.hazard, "description": s.description, "ramp": s.ramp} for s in SCENARIOS],
        "issues": [{"id": i.id, "name": i.name, "factor": i.factor, "fire": i.fire, "required": list(i.required),
                    "signature": list(i.signature), "actions": [{"tier": t, "text": x} for t, x in i.actions]} for i in ISSUES],
        "factors": [{"name": n, "description": d, "issue": i} for n, d, i in FIRE_FACTORS],
    }


@app.get("/api/state")
def state():
    return SESSION.state()


@app.get("/api/story")
def story():
    """Event log (newest first) and per-room risk history up to the current minute."""
    return SESSION.story()


class Control(BaseModel):
    action: str
    scenario: str | None = None
    seed: int | None = None
    speed: int | None = None
    tick: int | None = None
    n: int | None = None
    autoplay: bool | None = None


@app.post("/api/control")
def control(c: Control):
    if c.action not in ("play", "pause", "step", "seek", "speed", "end", "load"):
        raise HTTPException(400, "unknown action")
    if c.action == "load" and c.scenario not in SCENARIO:
        raise HTTPException(404, "unknown scenario")
    if c.action == "seek" and c.tick is None:
        raise HTTPException(400, "tick required")
    SESSION.control(c.action, **{k: v for k, v in c.model_dump().items() if v is not None and k != "action"})
    return SESSION.state()


@app.get("/api/series")
def series(sensors: str, window: int = 180):
    return SESSION.series([s for s in sensors.split(",") if s], min(max(window, 5), 180))


@app.get("/api/som/{zone}")
def som(zone: str):
    if zone not in SOMS:
        raise HTTPException(404, "unknown zone")
    return SESSION.som_view(zone)


@app.get("/api/evaluation")
def evaluation():
    return {k: v for k, v in EVAL.items()}


@app.post("/api/evaluation/run")
def run_evaluation():
    if EVAL["status"] != "running":
        threading.Thread(target=_run_eval, daemon=True).start()
        EVAL.update(status="running", progress=0.0)
    return {k: v for k, v in EVAL.items() if k != "result"}


@app.get("/api/dataset/{scenario}.csv", response_class=PlainTextResponse)
def dataset(scenario: str, seed: int = 1):
    if scenario not in SCENARIO:
        raise HTTPException(404, "unknown scenario")
    return PlainTextResponse(to_csv(generate(scenario, seed)), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="agni_{scenario}_seed{seed}.csv"'})


DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = DIST / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
