"""The detection pipeline, run tick by tick (causal: a tick only uses data up to that tick).

  1. Sensor health   -> stuck / out-of-range / isolated-jump channels are masked and reported as sensor faults
  2. Levels          -> load-aware limits (residual for load-dependent sensors) give each sensor Low..Critical
  3. Fire triangle   -> Heat, Fuel, Ignition scores per zone and the Fire Triangle Index (FTI)
  4. SOM             -> best-matching unit, pattern label and quantisation error per zone
  5. Diagnosis       -> evidence rules pick the issue(s) per zone; SOM can raise an early alert on its own
  6. Severity        -> max(sensor floor, triangle, SOM corroboration); later layers only raise, never lower
  7. Forecast        -> linear trend of the leading sensor: minutes to its next limit
  8. Alerts          -> opened, updated and closed (after 10 quiet minutes)

The static-threshold baseline (what a plain alarm panel does) is computed alongside for comparison.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .features import SCALE, feature_vector, level_aware, level_static, score, thresholds_up, tracked
from .model import ISSUE, LEVELS, SENSORS, ZONE_IDS, ZONE_SENSORS, Issue
from .simulator import IDX, ONSET, Run

FIRE_FAMILY = ["E1", "E2", "B1", "B2", "S1", "G1", "R1", "O1"]
SEPARATE = ["C1", "W1", "H1", "P1"]
LATCH = {"ELEC.supply_voltage": 15}          # intermittent signals: remember the worst level for N minutes
SOM_PERSIST = 3
UNKNOWN_PERSIST = 6
CLOSE_AFTER = 10


def suffix(sid: str) -> str:
    return sid.split(".", 1)[1]


@dataclass
class Config:
    use_som: bool = True
    use_triangle: bool = True
    use_health: bool = True
    load_aware: bool = True


@dataclass
class Alert:
    key: str
    zone: str
    issue: str
    opened: int
    severity: int = 0
    peak: int = 0
    last_seen: int = 0
    closed: int | None = None
    source: str = "rules"
    som_agrees: bool = False
    evidence: list = field(default_factory=list)
    eta: dict | None = None
    history: list = field(default_factory=list)      # (tick, severity)
    title: str | None = None

    def view(self, tick: int) -> dict:
        iss = ISSUE[self.issue]
        return {"key": self.key, "zone": self.zone, "issue": self.issue, "name": self.title or iss.name,
                "factor": iss.factor, "fire": iss.fire, "severity": self.severity, "severityName": LEVELS[self.severity],
                "peak": self.peak, "opened": self.opened, "closed": self.closed, "active": self.closed is None,
                "source": self.source, "somAgrees": self.som_agrees, "evidence": self.evidence, "eta": self.eta,
                "actions": [{"tier": t, "text": x} for t, x in iss.actions], "history": self.history[-60:],
                "ageMin": tick - self.opened}


class Pipeline:
    def __init__(self, run: Run, soms: dict | None, cfg: Config = Config()):
        self.run, self.soms, self.cfg = run, soms if cfg.use_som else None, cfg
        self.T = len(run.progress)
        S = len(SENSORS)
        self.health = np.zeros((self.T, S), dtype=int)         # 0 ok, 1 suspect, 2 stuck, 3 out of range
        self.level = np.zeros((self.T, S), dtype=int)
        self.static_level = np.zeros((self.T, S), dtype=int)
        self.alerts: dict[str, Alert] = {}
        self.ticks: list[dict] = []
        self._som_streak = {z: (None, 0) for z in ZONE_IDS}
        self._unk_streak = {z: 0 for z in ZONE_IDS}
        self._suspect = set()
        self._nuisance = {z: False for z in ZONE_IDS}

    # ---------------------------------------------------------------- 1. sensor health
    def _health(self, t: int):
        a = self.run.actual
        for i, s in enumerate(SENSORS):
            v = a[t, i]
            h = 0
            if not (s.phys[0] <= v <= s.phys[1]) or not np.isfinite(v):
                h = 3
            elif (s.noise > 0 and not s.binary and t >= 11 and np.ptp(a[t - 11:t + 1, i]) < 1e-9
                  and abs(v - s.phys[0]) > 1e-9):           # a stopped fan legitimately reads a flat 0
                h = 2
            elif s.jump_check:
                if i in self._suspect:
                    if abs((a[t, i] - self.run.expected[t, i]) / SCALE[i]) < 1.5:
                        self._suspect.discard(i)
                    elif self._corroborated(t, s, i):
                        self._suspect.discard(i)
                    else:
                        h = 1
                elif t >= 1 and abs((a[t, i] - self.run.expected[t, i]) - (a[t - 1, i] - self.run.expected[t - 1, i])) \
                        / SCALE[i] > 6 and not self._corroborated(t, s, i):
                    self._suspect.add(i)
                    h = 1
            self.health[t, i] = h

    def _corroborated(self, t, s, i):
        for o in ZONE_SENSORS[s.zone]:
            j = IDX[o.id]
            if j == i or o.group != "process" or o.binary:
                continue
            if abs((self.run.actual[t, j] - self.run.expected[t, j]) / SCALE[j]) > 1.5:
                return True
        return False

    # ---------------------------------------------------------------- main loop
    def run_all(self):
        for t in range(self.T):
            self.step(t)
        return self

    def step(self, t: int):
        r = self.run
        if self.cfg.use_health:
            self._health(t)
        ok = self.health[t] == 0
        for i, s in enumerate(SENSORS):
            v, e = r.actual[t, i], r.expected[t, i]
            self.static_level[t, i] = level_static(s, v)
            lv = level_aware(s, v, e) if self.cfg.load_aware else level_static(s, v)
            if s.id in LATCH and t > 0:
                lv = max(lv, int(self.level[max(0, t - LATCH[s.id]):t, i].max()))
            if s.id == "HB.hot_work" and v > 0.5:
                permit = r.actual[t, IDX["HB.hot_work_permit"]] > 0.5
                lv = 0 if permit else 2
            self.level[t, i] = lv if ok[i] else 0

        zones = {}
        candidates = {}
        for z in ZONE_IDS:
            zones[z], candidates[z] = self._zone(t, z, ok)
        self._update_alerts(t, candidates, zones)
        active = [a for a in self.alerts.values() if a.closed is None]
        for z in ZONE_IDS:
            za = [a for a in active if a.zone == z]
            zones[z]["severity"] = max([a.severity for a in za], default=0)
            zones[z]["alerts"] = [a.key for a in sorted(za, key=lambda a: -a.severity)]
        self.ticks.append({"t": t, "zones": zones,
                           "alarm": {z: max([a.severity for a in active if a.zone == z], default=0) for z in ZONE_IDS},
                           "static": {z: int(max(self.static_level[t, IDX[s.id]] for s in ZONE_SENSORS[z])) for z in ZONE_IDS},
                           "faults": [SENSORS[i].id for i in np.nonzero(self.health[t])[0]],
                           "alerts": [a.view(t) for a in self.alerts.values()
                                      if a.closed is None or t - a.closed < 30]})

    # ---------------------------------------------------------------- per zone
    def _zone(self, t, z, ok):
        r = self.run
        sens = ZONE_SENSORS[z]
        # 3. fire triangle
        tri = {"H": 0.0, "F": 0.0, "I": 0.0}
        tri_src = {"H": None, "F": None, "I": None}
        for s in sens:
            i = IDX[s.id]
            if s.role and ok[i]:
                sc = score(s, r.actual[t, i], r.expected[t, i])
                if s.id == "HB.hot_work" and r.actual[t, IDX["HB.hot_work_permit"]] > 0.5:
                    sc = 0.3 * sc                        # permitted, with fire watch
                if sc > tri[s.role]:
                    tri[s.role], tri_src[s.role] = sc, s.id
        a, b, c = sorted(tri.values(), reverse=True)
        fti = 100 * (0.25 * a + 0.45 * b + 0.30 * c)
        # Triangle closing: each side's level is its worst sensor level; a hot surface (absolute-scale sensor such as a
        # running exhaust) counts as a present ignition side. Two sides at Medium+ -> High; three sides, or two at
        # High+ -> Critical. One side alone never raises anything (that is what the sensor limits are for).
        side = {"H": 0, "F": 0, "I": 0}
        for s in sens:
            i = IDX[s.id]
            if s.role and ok[i]:
                lv_i = int(self.level[t, i])
                if s.tri_scale and score(s, r.actual[t, i], r.expected[t, i]) >= 0.6:
                    lv_i = max(lv_i, 1)
                side[s.role] = max(side[s.role], lv_i)
        n_med = sum(1 for v in side.values() if v >= 1)
        n_high = sum(1 for v in side.values() if v >= 2)
        fti_level = 3 if (n_med == 3 or n_high >= 2) else 2 if n_med >= 2 else 0

        # 4. SOM
        som = None
        if self.soms:
            zs = self.soms[z]
            x = feature_vector(r.actual[t], r.expected[t], zs.idx(), ~ok)
            i, j, qe = zs.bmu(x)
            label = zs.labels[i][j]
            contrib = sorted(zip(zs.sensor_ids, x), key=lambda p: -abs(p[1]))[:4]
            som = {"bmu": [i, j], "qe": round(qe, 3), "qeThreshold": round(zs.qe_threshold, 3),
                   "label": label, "unfamiliar": qe > zs.qe_threshold,
                   "contrib": [{"sensor": s, "z": round(float(v), 2)} for s, v in contrib if abs(v) > 0.5]}

        # 5. diagnosis
        lv = {suffix(s.id): int(self.level[t, IDX[s.id]]) for s in sens}
        cands = {}
        family = []
        for iss in [ISSUE[k] for k in FIRE_FAMILY + SEPARATE]:
            if z not in iss.zones:
                continue
            req = [k for k in iss.required if k in lv]
            if not req or max(lv[k] for k in req) < 1:
                continue
            ev_keys = [k for k in iss.required + iss.signature if k in lv]
            match = sum(score(s, r.actual[t, IDX[s.id]], r.expected[t, IDX[s.id]])
                        for s in sens if suffix(s.id) in iss.required and ok[IDX[s.id]])
            match += 0.5 * sum(score(s, r.actual[t, IDX[s.id]], r.expected[t, IDX[s.id]])
                               for s in sens if suffix(s.id) in iss.signature and ok[IDX[s.id]])
            floor = max(lv[k] for k in ev_keys)
            entry = {"issue": iss.id, "floor": floor, "match": match, "source": "rules"}
            if iss.id in FIRE_FAMILY:
                family.append(entry)
            else:
                cands[iss.id] = entry
        if family:
            best = max(family, key=lambda e: (e["match"], e["floor"]))
            if best["issue"] == "S1" and self._is_nuisance(t, z, ok):
                cands["N1"] = {"issue": "N1", "floor": 0 if lv.get("asd_obscuration", 0) < 3 else 3, "match": 1,
                               "source": "rules"}
            else:
                cands[best["issue"]] = best
        if "H1" in cands and "W1" in cands:
            cands.pop("H1")
        if "C1" in cands and "R1" in cands:
            cands["R1"]["floor"] = max(cands["R1"]["floor"], cands.pop("C1")["floor"])

        # SOM: early alert when its pattern persists, or unfamiliar-pattern alert
        if som:
            lab = som["label"]
            prev, n = self._som_streak[z]
            n = n + 1 if lab == prev else 1
            self._som_streak[z] = (lab, n)
            if lab and lab not in ("normal", "N1") and lab in ISSUE and z in ISSUE[lab].zones:
                fam_active = [k for k in cands if k in FIRE_FAMILY]
                if lab in cands:
                    cands[lab]["som"] = True
                elif n >= SOM_PERSIST and not (lab in FIRE_FAMILY and fam_active):
                    cands[lab] = {"issue": lab, "floor": 1, "match": 0, "source": "som", "som": True}
            self._unk_streak[z] = self._unk_streak[z] + 1 if som["unfamiliar"] else 0
            if self._unk_streak[z] >= UNKNOWN_PERSIST and not cands:
                cands["U0"] = {"issue": "U0", "floor": 1, "match": 0, "source": "som"}

        # sensor faults
        bad = [IDX[s.id] for s in sens if self.health[t, IDX[s.id]] > 0]
        if bad:
            cands["F1"] = {"issue": "F1", "floor": 0, "match": 0, "source": "health", "sensors": [SENSORS[i].id for i in bad]}

        # 6. severity
        for k, cnd in cands.items():
            sev = cnd["floor"]
            if self.cfg.use_triangle and ISSUE[k].fire:
                sev = max(sev, fti_level)
            if cnd.get("som") and k not in ("N1", "F1"):
                sev = max(sev, 1)
            cnd["severity"] = min(3, sev)

        notes = []
        if r.actual[t, IDX["HB.hot_work"]] > 0.5 and r.actual[t, IDX["HB.hot_work_permit"]] > 0.5 and z == "HB":
            notes.append("Permitted hot work in progress (fire watch)")
        if z == "UPS" and r.actual[t, IDX["UPS.maintenance"]] > 0.5:
            notes.append("Maintenance window: UPS discharge test")
        if z == "GEN" and r.actual[t, IDX["GEN.running"]] > 0.5:
            notes.append("Generator running (grid outage)")
        if z == "HA" and r.actual[t, IDX["HA.particle_large"]] > 0.45:
            notes.append("Large particles in the air (dust or mist)")

        zone = {"tri": {k: round(v, 3) for k, v in tri.items()}, "triSource": tri_src, "fti": round(fti, 1),
                "ftiLevel": fti_level, "sides": side, "som": som, "notes": notes,
                "readiness": self._readiness(t, z)}
        return zone, cands

    def _is_nuisance(self, t, z, ok):
        """Smoke detector reacting to dust or mist: large particles, no CO, no heat. Needs positive evidence;
        once recognised it stays recognised (hysteresis) while CO and heat stay quiet."""
        r = self.run
        pl, co, asd = f"{z}.particle_large", f"{z}.co_ppm", f"{z}.asd_obscuration"
        if pl not in IDX or co not in IDX:
            return False
        co_quiet = self.level[t, IDX[co]] == 0 and (r.actual[t, IDX[co]] - r.expected[t, IDX[co]]) / SCALE[IDX[co]] < 1.5
        heat_quiet = all((r.actual[t, IDX[s.id]] - r.expected[t, IDX[s.id]]) / SCALE[IDX[s.id]] < 1.5
                         for s in ZONE_SENSORS[z] if s.role == "H" and ok[IDX[s.id]])
        not_critical = self.level[t, IDX[asd]] < 3
        large = r.actual[t, IDX[pl]] > 0.32
        self._nuisance[z] = co_quiet and heat_quiet and not_critical and (large or self._nuisance[z])
        return self._nuisance[z]

    def _readiness(self, t, z):
        out = []
        for s in ZONE_SENSORS[z]:
            if s.group == "readiness":
                i = IDX[s.id]
                out.append({"sensor": s.id, "name": s.name, "value": round(float(self.run.actual[t, i]), 2), "unit": s.unit,
                            "level": int(self.level[t, i])})
        return out

    # ---------------------------------------------------------------- 7. evidence + forecast, 8. alert lifecycle
    def _evidence(self, t, z, issue: Issue, extra=None):
        r = self.run
        keys = set(issue.required + issue.signature)
        out = []
        for s in ZONE_SENSORS[z]:
            i = IDX[s.id]
            if suffix(s.id) not in keys and (not extra or s.id not in extra):
                continue
            v, e = float(r.actual[t, i]), float(r.expected[t, i])
            sc = score(s, v, e)
            if self.level[t, i] == 0 and sc < 0.1 and self.health[t, i] == 0:
                continue
            out.append({"sensor": s.id, "name": s.name, "value": round(v, 3), "expected": round(e, 3), "unit": s.unit,
                        "level": int(self.level[t, i]), "levelName": LEVELS[int(self.level[t, i])], "score": round(sc, 3),
                        "health": ["ok", "suspect", "stuck", "out of range"][int(self.health[t, i])],
                        "loadAware": s.load_aware, "role": s.role})
        out.sort(key=lambda e: (-e["level"], -e["score"]))
        return out

    def _forecast(self, t, evidence):
        r = self.run
        for ev in evidence:
            s = next(x for x in SENSORS if x.id == ev["sensor"])
            i = IDX[s.id]
            if s.binary or ev["health"] != "ok" or ev["level"] >= 3 or t < 10:
                continue
            w = 15
            ys = np.array([tracked(s, r.actual[k, i], r.expected[k, i]) for k in range(max(0, t - w + 1), t + 1)])
            xs = np.arange(len(ys))
            up = np.isfinite(s.hi[0]) or s.load_aware
            sign = 1 if up else -1
            limits = thresholds_up(s) if up else [s.lo[0], s.lo[1], s.lo[2]]
            nxt = ev["level"]
            if nxt >= 3 or not np.isfinite(limits[nxt]):
                continue
            slope = np.polyfit(xs, ys * sign, 1)[0]
            gap = limits[nxt] * sign - ys[-1] * sign
            if slope <= 1e-9 or gap <= 0:
                continue
            eta = gap / slope
            if eta <= 240:
                return {"sensor": s.id, "name": s.name, "toLevel": LEVELS[nxt + 1], "minutes": round(float(eta))}
        return None

    def _update_alerts(self, t, candidates, zones):
        seen = set()
        for z, cands in candidates.items():
            for k, c in cands.items():
                key = f"{z}:{k}"
                seen.add(key)
                a = self.alerts.get(key)
                if a is None or a.closed is not None:
                    if a is not None and a.closed is not None and t - a.closed <= CLOSE_AFTER:
                        a.closed = None                      # flapping: reopen the same alert
                    else:
                        a = Alert(key, z, k, t, source=c["source"])
                        self.alerts[key] = a
                iss = ISSUE[k]
                extra = c.get("sensors")
                if k == "U0" and zones[z]["som"]:
                    extra = [x["sensor"] for x in zones[z]["som"]["contrib"]]
                a.severity = c["severity"]
                a.peak = max(a.peak, a.severity)
                a.last_seen = t
                a.som_agrees = bool(c.get("som")) or a.som_agrees
                if c["source"] == "rules" and a.source == "som":
                    a.source = "som+rules"
                a.evidence = self._evidence(t, z, iss, extra)
                if k == "F1":
                    a.title = "Sensor fault: " + ", ".join(sorted({SENSORS[IDX[s]].name for s in extra or []}))
                a.eta = self._forecast(t, a.evidence) if k not in ("F1", "N1") else None
                a.history.append((t, a.severity))
        for key, a in self.alerts.items():
            if a.closed is None and key not in seen and t - a.last_seen >= CLOSE_AFTER:
                a.closed = t


# ---------------------------------------------------------------- run-level summaries

def first_tick(series, zones, threshold=1, after=ONSET):
    for t, row in enumerate(series):
        if t >= after and any(row[z] >= threshold for z in zones):
            return t
    return None


def summarize(p: Pipeline) -> dict:
    sc = p.run.scenario
    zones = list(sc.zones) or ZONE_IDS
    ours = [x["alarm"] for x in p.ticks]
    static = [x["static"] for x in p.ticks]
    t_ours = first_tick(ours, zones)
    t_static = first_tick(static, zones)
    t_crit = first_tick(static, zones, 3)
    t_high = first_tick(ours, zones, 2)
    t_static_high = first_tick(static, zones, 2)
    first_issue = None
    if t_ours is not None:
        for a in sorted(p.alerts.values(), key=lambda a: a.opened):
            if a.zone in zones and a.peak >= 1:
                first_issue = a.issue
                break
    correct = None
    if sc.issue:
        correct = any(a.issue == sc.issue and a.zone in zones for a in p.alerts.values())
    false_ours = sum(1 for a in p.alerts.values() if a.peak >= 1 and (not sc.hazard or a.zone not in sc.zones))
    false_static = 0
    for z in ZONE_IDS:
        if sc.hazard and z in sc.zones:
            continue
        for s in ZONE_SENSORS[z]:
            col = p.static_level[ONSET:, IDX[s.id]]
            false_static += int(np.sum((col[1:] >= 1) & (col[:-1] == 0)) + (col[0] >= 1))
    return {"scenario": sc.id, "seed": p.run.seed, "hazard": sc.hazard, "truth": sc.issue,
            "oursTick": t_ours, "oursHighTick": t_high, "staticHighTick": t_static_high, "staticTick": t_static, "criticalTick": t_crit, "firstIssue": first_issue,
            "diagnosisCorrect": correct, "falseOurs": false_ours, "falseStatic": false_static}
