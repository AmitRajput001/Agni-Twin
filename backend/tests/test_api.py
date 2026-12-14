from fastapi.testclient import TestClient

from agni.main import app

c = TestClient(app)


def test_meta_state_control_series_som():
    m = c.get("/api/meta").json()
    assert len(m["scenarios"]) == 17 and len(m["factors"]) == 12
    s = c.post("/api/control", json={"action": "load", "scenario": "CABLE_SMOULDER", "seed": 4}).json()
    assert s["scenario"]["id"] == "CABLE_SMOULDER" and s["tick"] == 0
    s = c.post("/api/control", json={"action": "seek", "tick": 120}).json()
    assert s["site"]["severity"] >= 2 and any(a["issue"] == "S1" for a in s["alerts"])
    ser = c.get("/api/series?sensors=HB.co_ppm").json()
    assert len(ser["series"]["HB.co_ppm"]["value"]) == 121
    som = c.get("/api/som/HB").json()
    assert som["rows"] == 12 and som["current"]["label"]
    assert c.get("/api/dataset/NORMAL.csv").status_code == 200
    assert c.post("/api/control", json={"action": "load", "scenario": "NOPE"}).status_code == 404
