"""Функціональні тести API."""
import os
import tempfile

# Тести за замовчуванням ідуть на тимчасовій SQLite, щоб не чіпати робочу базу.
# Перевірити на PostgreSQL:  SEAWAY_TEST_PG=postgresql://... python -m pytest
os.environ["DATABASE_URL"] = os.environ.get("SEAWAY_TEST_PG", "")
os.environ["SEAWAY_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_vessels_and_details():
    with TestClient(app) as c:
        vs = c.get("/api/vessels").json()
        assert len(vs) >= 6
        codes = {v["status"]["code"] for v in vs}
        assert {"loading", "underway", "anchored", "delivered"} <= codes
        v = next(v for v in vs if v["status"]["code"] == "underway")
        assert v["eta"]["eta_ts"] > v["position"]["ts"]
        ev = c.get(f"/api/vessels/{v['mmsi']}/events").json()
        assert ev["events"] and ev["upcoming"]
        tr = c.get(f"/api/vessels/{v['mmsi']}/track").json()
        assert len(tr["geometry"]["coordinates"]) > 10


def test_search_and_404():
    with TestClient(app) as c:
        assert [v["name"] for v in c.get("/api/vessels", params={"q": "amber"}).json()] == ["AMBER HORIZON"]
        assert c.get("/api/vessels/1").status_code == 404


def test_demo_speed_and_ws():
    with TestClient(app) as c:
        assert c.post("/api/demo/speed", json={"speed": 600}).json()["speed"] == 600
        with c.websocket_connect("/ws/live") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "positions" and len(msg["vessels"]) >= 6
