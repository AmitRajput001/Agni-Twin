"""Static model of the simulated data centre: zones, sensors, limits and fire-triangle roles.

Severity levels: 0 = Normal, 1 = Watch, 2 = Warning, 3 = Danger (code comments still say Low/Medium/High/Critical).

Each sensor has
  * value limits (static, what a plain threshold alarm would use),
  * optionally residual limits (measured - expected).  "Load-aware" sensors use residual limits for
    Medium/High, because their normal value changes with IT load or charge current; their absolute
    Critical limit is still always enforced,
  * a fire-triangle role: H (heat), F (fuel: combustible gas, vapour, smoke products, combustible load),
    I (ignition: arcing, overload, hot work, hot surfaces, electrical stress), or None.

All thresholds are illustrative, chosen from typical published practice (ASHRAE inlet envelope, BMS cell limits,
gas-detector alarm levels as fractions of the lower flammable limit). A real site must set its own.
"""
from __future__ import annotations

from dataclasses import dataclass, field

INF = float("inf")
LEVELS = ["Normal", "Watch", "Warning", "Danger"]


@dataclass(frozen=True)
class Zone:
    id: str
    name: str
    short: str
    description: str


ZONES = [
    Zone("HA", "Server Hall 1", "Hall 1", "40 server racks cooled by air unit CRAH-A"),
    Zone("HB", "Server Hall 2", "Hall 2", "40 server racks; chilled-water pipes and cables under the floor"),
    Zone("UPS", "Battery Room", "Battery", "Three lithium-ion cabinets, a lead-acid bank and a fire-gas cylinder"),
    Zone("ELEC", "Power Room", "Power", "Main switchboard, busbars and power units"),
    Zone("COOL", "Cooling Plant", "Cooling", "Chiller, CRAH-A fans and the cooling-gas circuit"),
    Zone("GEN", "Generator Yard", "Generator", "Diesel generator, fuel tank and fuel lines"),
]
ZONE_IDS = [z.id for z in ZONES]


@dataclass
class Sensor:
    id: str
    zone: str
    name: str
    unit: str
    base: float                         # nominal value, used for triangle scaling
    noise: float                        # measurement noise (std)
    role: str | None = None             # 'H', 'F', 'I' or None
    group: str = "process"              # process | context | readiness
    hi: tuple = (INF, INF, INF)         # value limits Medium/High/Critical (upwards)
    lo: tuple = (-INF, -INF, -INF)      # value limits Medium/High/Critical (downwards)
    resid: tuple | None = None          # residual limits (upwards) for load-aware sensors
    binary: bool = False
    jump_check: bool = False            # eligible for the isolated-jump sensor-fault check
    phys: tuple = (-INF, INF)           # physically possible range
    tri_scale: tuple | None = None      # (low, high) absolute scale for the triangle score
    in_som: bool = True
    description: str = ""

    @property
    def load_aware(self) -> bool:
        return self.resid is not None


def _hall(z: str) -> list[Sensor]:
    return [
        Sensor(f"{z}.inlet_temp", z, "Rack inlet temperature (max)", "°C", 20, 0.25, "H", hi=(27, 32, 35), resid=(3, 6, 9),
               jump_check=True, phys=(-10, 90), description="Front-of-rack air; ASHRAE recommended up to 27 °C"),
        Sensor(f"{z}.outlet_temp", z, "Rack outlet temperature (max)", "°C", 30, 0.35, "H", hi=(40, 45, 50), resid=(4, 8, 12),
               jump_check=True, phys=(-10, 120)),
        Sensor(f"{z}.asd_obscuration", z, "Aspirating smoke detector", "%obs/m", 0.008, 0.002, "F", hi=(0.05, 0.10, 0.20),
               jump_check=True, phys=(0, 20), description="Very-early-warning smoke, continuous analogue reading"),
        Sensor(f"{z}.co_ppm", z, "Carbon monoxide", "ppm", 1.0, 0.3, "F", hi=(9, 25, 50), jump_check=True, phys=(0, 2000),
               description="Smouldering produces CO; dust does not"),
        Sensor(f"{z}.particle_large", z, "Large-particle fraction", "ratio", 0.2, 0.02, None, group="context", phys=(0, 1),
               description="Particle-counter size split: dust/mist are large, smoke is fine"),
        Sensor(f"{z}.rh_pct", z, "Relative humidity", "%", 45, 0.5, "I", hi=(65, 75, 85), lo=(25, 20, 15), phys=(0, 100),
               tri_scale=None, description="High = condensation and tracking; low = static discharge"),
        Sensor(f"{z}.pdu_current", z, "Worst PDU current (32 A rated)", "A", 18, 0.3, "I", hi=(28, 30, 32), phys=(0, 80)),
    ]


SENSORS: list[Sensor] = [
    *_hall("HA"),
    Sensor("HA.suppression_pressure", "HA", "Gas suppression cylinder pressure", "%", 100, 0.1, None, group="readiness",
           lo=(95, 90, 80), phys=(0, 120), in_som=False),
    *_hall("HB"),
    Sensor("HB.leak_tape", "HB", "Leak-detection tape (under floor, by PDU row)", "on/off", 0, 0, "I", hi=(0.5, 0.5, INF),
           binary=True, phys=(0, 1)),
    Sensor("HB.loop_pressure", "HB", "Chilled-water loop pressure", "bar", 3.5, 0.02, None, lo=(3.2, 2.8, 2.4), phys=(0, 10)),
    Sensor("HB.hot_work", "HB", "Hot work detected (camera analytics)", "on/off", 0, 0, "I", hi=(0.5, INF, INF), binary=True,
           phys=(0, 1), description="Welding/grinding/cutting seen by the camera system"),
    Sensor("HB.hot_work_permit", "HB", "Hot-work permit active", "on/off", 0, 0, None, group="context", binary=True,
           phys=(0, 1), in_som=False),
    Sensor("HB.combustible_load", "HB", "Combustible load index (housekeeping)", "0-100", 15, 0.5, "F", hi=(40, 70, 90),
           phys=(0, 100), description="Cardboard, packaging and stored material seen in the hall"),
    Sensor("HB.asd_airflow", "HB", "Smoke detector sampling airflow", "%", 100, 0.3, None, group="readiness",
           lo=(85, 70, 50), phys=(0, 150), in_som=False),

    Sensor("UPS.cell_temp", "UPS", "Li-ion cabinet 2 hottest cell", "°C", 25, 0.15, "H", hi=(35, 45, 55), resid=(2, 5, 10),
           jump_check=True, phys=(-10, 200)),
    Sensor("UPS.cell_vspread", "UPS", "Li-ion cabinet 2 cell voltage spread", "mV", 15, 1.5, "I", hi=(40, 80, 150), phys=(0, 2000),
           description="Growing imbalance points to an internal short"),
    Sensor("UPS.offgas_ppm", "UPS", "Li-ion electrolyte off-gas", "ppm", 0.5, 0.15, "F", hi=(5, 25, 100), jump_check=True,
           phys=(0, 10000), description="Electrolyte vapour appears before smoke"),
    Sensor("UPS.h2_pct", "UPS", "Hydrogen (VRLA bank)", "% vol", 0.05, 0.01, "F", hi=(0.4, 1.0, 2.0), jump_check=True,
           phys=(0, 100), description="Lower flammable limit is 4 % by volume"),
    Sensor("UPS.extract_fan", "UPS", "Battery-room extract fan", "on/off", 1, 0, None, lo=(0.5, -INF, -INF), binary=True,
           phys=(0, 1)),
    Sensor("UPS.ups_current", "UPS", "UPS battery current", "A", 20, 1.0, None, group="context", phys=(-50, 1000), in_som=False),
    Sensor("UPS.room_temp", "UPS", "Battery room temperature", "°C", 24, 0.2, "H", hi=(30, 35, 40), resid=(3, 6, 10),
           jump_check=True, phys=(-10, 120)),
    Sensor("UPS.asd_obscuration", "UPS", "Aspirating smoke detector", "%obs/m", 0.008, 0.002, "F", hi=(0.05, 0.10, 0.20),
           jump_check=True, phys=(0, 20)),
    Sensor("UPS.co_ppm", "UPS", "Carbon monoxide", "ppm", 1.0, 0.3, "F", hi=(9, 25, 50), jump_check=True, phys=(0, 2000)),
    Sensor("UPS.maintenance", "UPS", "Maintenance window (battery test)", "on/off", 0, 0, None, group="context", binary=True,
           phys=(0, 1), in_som=False),
    Sensor("UPS.suppression_pressure", "UPS", "Gas suppression cylinder pressure", "%", 100, 0.1, None, group="readiness",
           lo=(95, 90, 80), phys=(0, 120), in_som=False),
    Sensor("UPS.gas_room_door", "UPS", "Gas-protected room door open", "on/off", 0, 0, None, group="readiness",
           hi=(0.5, INF, INF), binary=True, phys=(0, 1), in_som=False),

    Sensor("ELEC.joint_temp", "ELEC", "Busbar joint temperature (worst)", "°C", 45, 0.3, "H", hi=(70, 90, 105), resid=(8, 15, 25),
           jump_check=True, phys=(-10, 300)),
    Sensor("ELEC.busbar_current", "ELEC", "Busbar current", "A", 1100, 5, None, group="context", phys=(0, 5000), in_som=False),
    Sensor("ELEC.ultrasonic_db", "ELEC", "Ultrasonic emission (arcing/tracking)", "dBµV", 5, 1.0, "I", hi=(15, 25, 35),
           phys=(0, 120)),
    Sensor("ELEC.supply_voltage", "ELEC", "Incoming supply voltage", "V", 415, 1.5, "I", hi=(440, 456, 475), lo=(390, 374, 355),
           phys=(0, 1000), description="Grid surges and sags stress insulation"),
    Sensor("ELEC.grid_ok", "ELEC", "Grid supply available", "on/off", 1, 0, None, group="context", binary=True, phys=(0, 1),
           in_som=False),
    Sensor("ELEC.room_temp", "ELEC", "Electrical room temperature", "°C", 26, 0.2, "H", hi=(32, 38, 45), resid=(3, 6, 10),
           jump_check=True, phys=(-10, 120)),
    Sensor("ELEC.asd_obscuration", "ELEC", "Aspirating smoke detector", "%obs/m", 0.008, 0.002, "F", hi=(0.05, 0.10, 0.20),
           jump_check=True, phys=(0, 20)),
    Sensor("ELEC.co_ppm", "ELEC", "Carbon monoxide", "ppm", 1.0, 0.3, "F", hi=(9, 25, 50), jump_check=True, phys=(0, 2000)),

    Sensor("COOL.crah_fan", "COOL", "CRAH-A fan speed (cools Hall 1)", "%", 75, 1.0, None, lo=(60, 30, 10), phys=(0, 110)),
    Sensor("COOL.chw_supply", "COOL", "Chilled-water supply temperature", "°C", 12, 0.1, "H", hi=(14, 16, 18), phys=(0, 40)),
    Sensor("COOL.refrigerant_ppm", "COOL", "Refrigerant (A2L, mildly flammable)", "ppm", 50, 10, "F", hi=(1000, 5000, 25000),
           jump_check=True, phys=(0, 500000)),
    Sensor("COOL.motor_temp", "COOL", "Compressor motor surface temperature", "°C", 62, 0.5, "I", hi=(80, 95, 110),
           resid=(10, 20, 30), jump_check=True, phys=(-10, 300), tri_scale=(60, 110)),
    Sensor("COOL.room_temp", "COOL", "Plant room temperature", "°C", 30, 0.2, "H", hi=(38, 42, 48), resid=(4, 8, 12),
           jump_check=True, phys=(-10, 120)),
    Sensor("COOL.sprinkler_pressure", "COOL", "Pre-action sprinkler pressure", "bar", 8, 0.03, None, group="readiness",
           lo=(7, 6, 5), phys=(0, 20), in_som=False),

    Sensor("GEN.running", "GEN", "Generator running", "on/off", 0, 0, None, group="context", binary=True, phys=(0, 1),
           in_som=False),
    Sensor("GEN.fuel_vapour", "GEN", "Diesel vapour", "% LEL", 0.2, 0.1, "F", hi=(5, 10, 20), jump_check=True, phys=(0, 100)),
    Sensor("GEN.exhaust_temp", "GEN", "Exhaust manifold temperature", "°C", 40, 2.0, "I", hi=(520, 560, 600), resid=(40, 80, 120),
           phys=(-10, 900), tri_scale=(100, 400), description="A hot surface: harmless alone, an ignition source near fuel"),
    Sensor("GEN.fuel_level", "GEN", "Day-tank fuel level", "%", 90, 0.1, None, group="context", phys=(0, 100), in_som=False),
]

SENSOR = {s.id: s for s in SENSORS}
ZONE_SENSORS = {z: [s for s in SENSORS if s.zone == z] for z in ZONE_IDS}
SOM_SENSORS = {z: [s for s in ZONE_SENSORS[z] if s.in_som] for z in ZONE_IDS}


@dataclass(frozen=True)
class Issue:
    id: str
    name: str
    factor: str
    fire: bool                          # a fire precursor (triangle can raise severity)
    zones: tuple
    required: tuple                     # sensor-name suffixes: at least one must be at Medium or above
    signature: tuple = ()               # supporting sensor-name suffixes
    actions: tuple = field(default=())  # (tier, text)


ISSUES = [
    Issue("E1", "Overheating power joint", "Electrical", True, ("ELEC",), ("joint_temp",),
          ("ultrasonic_db", "co_ppm", "asd_obscuration", "room_temp"),
          (("now", "Call the on-duty electrician and log an urgent ticket"),
           ("now", "Take thermal-camera pictures of the switchboard every minute"),
           ("ask", "Move load away from the hot busbar section"),
           ("expert", "Switch off and tighten the joint (licensed electrician only)"))),
    Issue("E2", "Sparking from power surges", "Electrical", True, ("ELEC",), ("ultrasonic_db", "supply_voltage"),
          ("joint_temp", "co_ppm", "asd_obscuration"),
          (("now", "Call the on-duty electrician; record the power-quality event"),
           ("ask", "Run critical load from UPS / generator until the grid settles"),
           ("expert", "Inspect the switchgear and surge protectors"))),
    Issue("B1", "Lithium battery overheating", "Li-ion battery", True, ("UPS",),
          ("cell_temp", "offgas_ppm", "cell_vspread"), ("asd_obscuration", "co_ppm", "room_temp"),
          (("now", "Call the on-duty engineer and the battery supplier"),
           ("now", "Read cell data and gas sensors every second; start camera recording"),
           ("ask", "Stop charging cabinet 2 and disconnect it"),
           ("ask", "Shift UPS load to the other cabinets and check backup time"),
           ("expert", "Remove the faulty module wearing protective gear"))),
    Issue("B2", "Hydrogen gas building up", "VRLA battery", True, ("UPS",),
          ("h2_pct", "extract_fan"), (),
          (("now", "Warn people in the battery room"),
           ("ask", "Stop the fast-charge"),
           ("expert", "Fix the exhaust fan; keep sparks out of the room until hydrogen falls below 0.4 %"))),
    Issue("C1", "Cooling stopped, racks heating up", "Cooling", False, ("HA", "HB", "COOL"),
          ("inlet_temp", "outlet_temp", "crah_fan", "chw_supply"), ("pdu_current",),
          (("now", "Tell the on-duty engineer that backup cooling is lost"),
           ("ask", "Start the standby cooling unit"),
           ("ask", "Move or slow down workloads in the hot hall"))),
    Issue("S1", "Smouldering cable / early smoke", "Smoke", True, ("HA", "HB", "UPS", "ELEC"),
          ("asd_obscuration", "co_ppm"), ("inlet_temp", "outlet_temp"),
          (("now", "Send the fire marshal to check with a thermal camera"),
           ("ask", "Switch off the suspect rack row or cable route"),
           ("never", "Fire alarm and gas release stay with the certified fire panel"))),
    Issue("G1", "Diesel leak near hot generator", "Generator & fuel", True, ("GEN",), ("fuel_vapour",), ("exhaust_temp",),
          (("now", "Raise an alarm in the generator yard"),
           ("ask", "Stop the generator and go back to grid or UPS"),
           ("expert", "Close the fuel valve and clean up the spill"))),
    Issue("R1", "Cooling-gas leak near hot motor", "Refrigerant", True, ("COOL",), ("refrigerant_ppm",),
          ("motor_temp", "chw_supply"),
          (("now", "Turn on extra ventilation in the plant room"),
           ("ask", "Stop the leaking compressor"),
           ("expert", "Repair the leak and recover the gas (certified technician)"))),
    Issue("W1", "Water leak near power", "Water", False, ("HB",), ("leak_tape", "loop_pressure"), ("rh_pct",),
          (("now", "Find the wet spot on the leak-tape map"),
           ("ask", "Close the chilled-water valve for that branch"),
           ("expert", "Switch off nearby power units before mopping up"))),
    Issue("H1", "Air too damp or too dry", "Humidity", False, ("HA", "HB"), ("rh_pct",), (),
          (("now", "Tell the on-duty engineer"),
           ("ask", "Change the humidifier / dehumidifier settings"))),
    Issue("O1", "Welding without a permit", "Human & operations", True, ("HB",),
          ("hot_work", "combustible_load"), ("co_ppm", "asd_obscuration"),
          (("now", "Send security and a fire marshal to the hall"),
           ("ask", "Stop the welding until a permit and fire watch are in place"),
           ("expert", "Move cardboard and packaging out of the hall"))),
    Issue("P1", "Fire protection not ready", "Readiness", False, ("HA", "HB", "UPS", "COOL"),
          ("suppression_pressure", "gas_room_door", "asd_airflow", "sprinkler_pressure"), (),
          (("now", "Book the fire-system contractor"),
           ("now", "Watch the unprotected room more closely"),
           ("never", "Only the certified contractor may service fire systems"))),
    Issue("N1", "Probably just dust (not a fire)", "Nuisance", False, ("HA", "HB", "UPS", "ELEC"),
          ("asd_obscuration",), ("particle_large",),
          (("now", "Ask whether cleaning or building work is going on"),
           ("never", "The real smoke detector keeps its own alarm limits"))),
    Issue("F1", "Broken sensor", "Sensor health", False, tuple(ZONE_IDS), (), (),
          (("now", "Book a sensor repair"),
           ("now", "Ignore this sensor and trust its neighbours"))),
    Issue("U0", "Never-seen-before pattern", "Unknown", False, tuple(ZONE_IDS), (), (),
          (("now", "Show the evidence to the on-duty engineer"),)),
]
ISSUE = {i.id: i for i in ISSUES}

FIRE_FACTORS = [
    ("Electrical hot spots", "Loose or corroded busbar joints and overloads heat up for hours before igniting.", "E1"),
    ("Arcing & grid surges", "Voltage surges and tracking produce arcing, seen first in ultrasound.", "E2"),
    ("Li-ion UPS batteries", "Cell faults lead to off-gas and thermal runaway that spreads between cells.", "B1"),
    ("VRLA hydrogen", "Charging lead-acid batteries release hydrogen; a failed extract fan lets it build up.", "B2"),
    ("Cooling failure", "Lost cooling overheats racks, cables and power supplies within minutes.", "C1"),
    ("Smouldering cables", "Overheated insulation smoulders under floors and in trays, producing smoke and CO.", "S1"),
    ("Generator & fuel", "Diesel leaks near a hot exhaust during a grid outage.", "G1"),
    ("Refrigerant (A2L)", "Newer refrigerants are mildly flammable; a leak near a hot motor is a risk.", "R1"),
    ("Water near power", "Leaks from cooling loops reach PDUs and cables.", "W1"),
    ("Humidity", "Monsoon humidity causes condensation and tracking; very dry air causes static.", "H1"),
    ("Human & operations", "Hot work without a permit and stored combustibles (cardboard, packaging).", "O1"),
    ("Protection readiness", "Leaked suppression agent, rooms left open, impaired detection.", "P1"),
]
