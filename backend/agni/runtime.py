"""Live session: one scenario at a time, revealed minute by minute like a live feed.

The whole run is generated and analysed when a scenario is loaded (the pipeline is causal: tick t only uses
data up to t), so play, pause, step, scrub back and replay all show exactly what the twin knew at that minute.
"""
from __future__ import annotations

import random
import threading
import time

import numpy as np

from .detect import Pipeline
from .model import LEVELS, SENSORS, ZONE_IDS, ZONES
from .simulator import IDX, ONSET, SCENARIO, generate

SPEEDS = [1, 2, 4, 8, 16]


class Session:
    def __init__(self, soms):
        self.soms = soms
        self.lock = threading.RLock()
        self.speed = 4
        self.playing = False
        self.load("LIION_RUNAWAY", 1)
        threading.Thread(target=self._clock, daemon=True).start()

    # ------------------------------------------------------------------ control
    def load(self, scenario: str, seed: int | None = None):
        if scenario not in SCENARIO:
            raise KeyError(scenario)
        seed = seed if seed is not None else random.randint(1, 9999)
        run = generate(scenario, seed)
        pipe = Pipeline(run, self.soms).run_all()
        with self.lock:
            self.run, self.pipe, self.seed = run, pipe, seed
            self.tick = 0
            self.total = len(run.progress)
            self.events = self._build_events()

    def control(self, action: str, **kw):
        with self.lock:
            if action == "play":
                if self.tick >= self.total - 1:
                    self.tick = 0
                self.playing = True
            elif action == "pause":
                self.playing = False
            elif action == "step":
                self.playing = False
                self.tick = min(self.total - 1, self.tick + int(kw.get("n", 1)))
            elif action == "seek":
                self.tick = int(np.clip(int(kw["tick"]), 0, self.total - 1))
            elif action == "speed":
                self.speed = int(kw["speed"]) if int(kw["speed"]) in SPEEDS else self.speed
            elif action == "end":
                self.playing = False
                self.tick = self.total - 1
        if action == "load":
            playing = self.playing
            self.load(kw["scenario"], kw.get("seed"))
            with self.lock:
                self.playing = playing or bool(kw.get("autoplay"))

    def _clock(self):
        while True:
            time.sleep(1.0 / max(1, self.speed))
            with self.lock:
                if self.playing:
                    if self.tick < self.total - 1:
                        self.tick += 1
                    else:
                        self.playing = False

    # ------------------------------------------------------------------ views
    def clock_label(self, t):
        h = self.run.hours[t]
        return f"{int(h):02d}:{int(round((h % 1) * 60)) % 60:02d}"

    def state(self) -> dict:
        with self.lock:
            t, run, pipe = self.tick, self.run, self.pipe
            snap = pipe.ticks[t]
            sc = run.scenario
            sensors = []
            for i, s in enumerate(SENSORS):
                v, e = float(run.actual[t, i]), float(run.expected[t, i])
                sensors.append({"id": s.id, "value": round(v, 4), "expected": round(e, 4), "level": int(pipe.level[t, i]),
                                "staticLevel": int(pipe.static_level[t, i]),
                                "health": ["ok", "suspect", "stuck", "out of range"][int(pipe.health[t, i])]})
            zones = []
            for z in ZONES:
                zs = snap["zones"][z.id]
                zones.append({"id": z.id, "name": z.name, **zs, "severityName": LEVELS[zs["severity"]]})
            site = max(zs["severity"] for zs in zones)
            return {
                "tick": t, "total": self.total, "clock": self.clock_label(t), "minutesSinceStart": t,
                "playing": self.playing, "speed": self.speed, "seed": self.seed,
                "scenario": {"id": sc.id, "name": sc.name, "factor": sc.factor, "description": sc.description,
                             "zones": list(sc.zones), "hazard": sc.hazard, "onsetClock": self.clock_label(ONSET)},
                "site": {"severity": site, "severityName": LEVELS[site], "maxFti": max(zs["fti"] for zs in zones),
                         "openAlerts": sum(1 for a in snap["alerts"] if a["active"] and a["severity"] >= 1)},
                "zones": zones, "alerts": sorted(snap["alerts"], key=lambda a: (not a["active"], -a["severity"], a["opened"])),
                "sensors": sensors, "faults": snap["faults"], "leadTime": self._lead(t),
                "dataLabel": "SIMULATED DATA",
            }

    def _lead(self, t):
        sc = self.run.scenario
        zones = list(sc.zones) or ZONE_IDS

        def first(key, thr=1):
            for k in range(ONSET, t + 1):
                if any(self.pipe.ticks[k][key][z] >= thr for z in zones):
                    return k
            return None
        ours, static, crit = first("alarm"), first("static"), first("static", 3)
        return {"zones": zones, "ours": ours, "static": static, "critical": crit,
                "oursClock": self.clock_label(ours) if ours is not None else None,
                "staticClock": self.clock_label(static) if static is not None else None,
                "criticalClock": self.clock_label(crit) if crit is not None else None,
                "aheadOfStatic": (static - ours) if ours is not None and static is not None else None,
                "aheadOfCritical": (crit - ours) if ours is not None and crit is not None else None}

    def _build_events(self) -> list[dict]:
        """Plain-language event log: alert opened / level changed / cleared, plus when the drill's fault begins."""
        names = {z.id: z.name for z in ZONES}
        ev, prev = [], {}
        sc = self.run.scenario
        if sc.zones and sc.id != "NORMAL":
            ev.append({"t": ONSET, "zone": sc.zones[0], "kind": "drill", "severity": 0, "issue": None,
                       "text": f"Drill: '{sc.name}' starts now (the twin is not told)"})
        for k, snap in enumerate(self.pipe.ticks):
            for a in snap["alerts"]:
                key, sev, act = a["key"], a["severity"], a["active"]
                zn = names.get(a["zone"], a["zone"])
                p = prev.get(key)
                if act and (p is None or not p[1]):
                    how = " (spotted by the pattern map)" if a.get("source") == "som" else ""
                    ev.append({"t": k, "zone": a["zone"], "kind": "open", "severity": sev, "issue": a["issue"],
                               "text": f"{zn}: {a['name']}{how}"})
                elif act and p and sev != p[0]:
                    ev.append({"t": k, "zone": a["zone"], "kind": "up" if sev > p[0] else "down", "severity": sev,
                               "issue": a["issue"], "text": f"{zn}: {'raised' if sev > p[0] else 'lowered'} to {LEVELS[sev]}"})
                elif not act and p and p[1]:
                    ev.append({"t": k, "zone": a["zone"], "kind": "clear", "severity": 0, "issue": a["issue"],
                               "text": f"{zn}: {a['name']} cleared"})
                prev[key] = (sev, act)
        ev.sort(key=lambda e: e["t"])
        return ev

    def story(self) -> dict:
        with self.lock:
            t = self.tick
            ev = [dict(e, clock=self.clock_label(e["t"])) for e in self.events if e["t"] <= t]
            sev = {z: [self.pipe.ticks[k]["zones"][z]["severity"] for k in range(t + 1)] for z in ZONE_IDS}
            fti = {z: [round(self.pipe.ticks[k]["zones"][z]["fti"], 1) for k in range(t + 1)] for z in ZONE_IDS}
            return {"tick": t, "clock": [self.clock_label(k) for k in range(t + 1)], "events": ev[::-1],
                    "severity": sev, "risk": fti}

    def series(self, ids: list[str], window: int = 180) -> dict:
        with self.lock:
            t, run, pipe = self.tick, self.run, self.pipe
            lo = max(0, t - window + 1)
            out = {"ticks": list(range(lo, t + 1)), "clock": [self.clock_label(k) for k in range(lo, t + 1)], "series": {}}
            for sid in ids:
                if sid not in IDX:
                    continue
                i = IDX[sid]
                s = SENSORS[i]
                out["series"][sid] = {
                    "value": [round(float(x), 4) for x in run.actual[lo:t + 1, i]],
                    "expected": [round(float(x), 4) for x in run.expected[lo:t + 1, i]],
                    "level": [int(x) for x in pipe.level[lo:t + 1, i]],
                    "health": [int(x) for x in pipe.health[lo:t + 1, i]],
                }
            return out

    def som_view(self, zone: str) -> dict:
        zs = self.soms[zone]
        with self.lock:
            t = self.tick
            trail = []
            for k in range(max(0, t - 40), t + 1):
                s = self.pipe.ticks[k]["zones"][zone]["som"]
                if s:
                    trail.append({"t": k, "bmu": s["bmu"], "qe": s["qe"], "label": s["label"]})
            cur = self.pipe.ticks[t]["zones"][zone]["som"]
        um = zs.umatrix
        return {"zone": zone, "rows": len(zs.labels), "cols": len(zs.labels[0]), "labels": zs.labels,
                "umatrix": [[round(float(x), 3) for x in row] for row in (um / max(um.max(), 1e-9))],
                "hits": zs.hits.astype(int).tolist(), "sensors": zs.sensor_ids, "qeThreshold": zs.qe_threshold,
                "trail": trail, "current": cur}

