"""Обробка живого AIS-потоку без мережі: подаємо повідомлення у форматі AISStream."""
import os
import tempfile
import time
from datetime import datetime, timezone

os.environ["DATABASE_URL"] = os.environ.get("SEAWAY_TEST_PG", "")
os.environ["SEAWAY_DB"] = os.path.join(tempfile.mkdtemp(), "ais.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import aisstream  # noqa: E402
from app.main import app  # noqa: E402


def _t(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S.000000000 +0000 UTC")


def _static(mmsi, name, dest, eta_ts, length=300, stype=71):
    e = datetime.fromtimestamp(eta_ts, timezone.utc)
    return {"MessageType": "ShipStaticData", "MetaData": {"MMSI": mmsi, "ShipName": name, "time_utc": _t(time.time())},
            "Message": {"ShipStaticData": {"Name": name, "ImoNumber": 9300001, "Type": stype, "Destination": dest,
                                           "Dimension": {"A": length - 50, "B": 50, "C": 20, "D": 20},
                                           "Eta": {"Month": e.month, "Day": e.day, "Hour": e.hour, "Minute": e.minute}}}}


def _pos(mmsi, name, ts, lat, lon, sog=15.0):
    return {"MessageType": "PositionReport", "MetaData": {"MMSI": mmsi, "ShipName": name, "time_utc": _t(ts)},
            "Message": {"PositionReport": {"Latitude": lat, "Longitude": lon, "Sog": sog, "Cog": 300,
                                           "TrueHeading": 300, "NavigationalStatus": 0}}}


def test_gdansk_destination_regex():
    for d in ["GDANSK", "PL GDN", "PLGDN", "GDAŃSK", "gdansk via rotterdam"]:
        assert aisstream.is_gdansk(d), d
    for d in ["GDYNIA", "ROTTERDAM", "", None]:
        assert not aisstream.is_gdansk(d), d


def test_ais_eta_without_year():
    now = datetime(2026, 12, 11, tzinfo=timezone.utc).timestamp()
    ts = aisstream.parse_ais_eta({"Month": 1, "Day": 7, "Hour": 10, "Minute": 30}, now)
    assert datetime.fromtimestamp(ts, timezone.utc).year == 2027
    assert aisstream.parse_ais_eta({"Month": 0, "Day": 0, "Hour": 24, "Minute": 60}, now) is None


def test_real_vessel_bound_to_gdansk_gets_eta():
    with TestClient(app) as c:
        ing = aisstream.Ingestor()
        now = time.time()
        # реальне судно в Червоному морі, що йде в Гданськ
        ing.handle(_static(229000111, "REAL TRADER", "PL GDN", now + 20 * 86400))
        for i in range(30):
            ing.handle(_pos(229000111, "REAL TRADER", now - (30 - i) * 3600, 27.4 + i * 0.07, 33.95 - i * 0.04))
        # чуже судно біля Суецу (іде в Роттердам) — не зберігаємо
        ing.handle(_static(229000222, "OTHER", "ROTTERDAM", now + 9 * 86400))
        ing.handle(_pos(229000222, "OTHER", now - 600, 29.9, 32.5))
        # судно на Балтиці — зберігаємо для живої карти
        ing.handle(_pos(261000333, "BALTIC FERRY", now - 300, 54.6, 18.7, 12))
        ing.flush()

        vs = c.get("/api/vessels").json()
        real = [v for v in vs if v["source"] == "aisstream"]
        assert [v["name"] for v in real] == ["REAL TRADER"]
        r = real[0]
        assert r["real"]["on_route"] is True
        assert r["eta"]["ais_eta_ts"] and r["eta"]["eta_ts"] > now
        assert 0.4 < r["progress"]["frac"] < 0.8
        ev = c.get(f"/api/vessels/{r['mmsi']}/events").json()
        assert ev["upcoming"] and ev["upcoming"][-1]["zone"] == "PLGDN"
        assert len(c.get(f"/api/vessels/{r['mmsi']}/remaining").json()["geometry"]["coordinates"]) > 5
        live = c.get("/api/live").json()
        assert {x["mmsi"] for x in live} == {261000333}  # жива Балтика: лише свіжі позиції
        assert c.get("/api/vessels", params={"q": "other"}).json() == []  # чуже судно не потрапило в базу


def test_real_vessel_bound_to_shanghai():
    with TestClient(app) as c:
        ing = aisstream.Ingestor()
        now = time.time()
        # великий контейнеровоз у Малаккській протоці, іде в Шанхай
        ing.handle(_static(477000555, "EAST BOUND", "CN SHA", now + 9 * 86400))
        for i in range(12):
            ing.handle(_pos(477000555, "EAST BOUND", now - (12 - i) * 3600, 2.9 + i * 0.1, 100.9 - i * 0.12))
        # маленьке каботажне судно в Шанхай — не цікавить
        ing.handle(_static(413000666, "COASTER", "SHANGHAI", now + 86400, length=90, stype=70))
        ing.handle(_pos(413000666, "COASTER", now - 600, 30.5, 122.3))
        ing.flush()
        real = [v for v in c.get("/api/vessels").json() if v["source"] == "aisstream"]
        east = [v for v in real if v["name"] == "EAST BOUND"]
        assert east and east[0]["voyage"]["route_id"] == "GDN-SHA"
        assert east[0]["voyage"]["destination_name"] == "Шанхай"
        assert east[0]["eta"]["eta_ts"] > now
        assert not any(v["name"] == "COASTER" for v in real)
