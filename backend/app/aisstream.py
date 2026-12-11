"""Клієнт живого AIS-потоку AISStream.io (WebSocket).

Що робимо з потоком:
  * Південна Балтика (біля Гданська): зберігаємо всі судна — для живої карти.
  * Ключові точки маршруту (Шанхай, Малакка, Аден, Суец, Гібралтар, Ла-Манш):
    зберігаємо лише судна, у яких в AIS-полі Destination вказано Гданськ.
    Так ми знаходимо РЕАЛЬНІ судна, що зараз ідуть у Гданськ.
  * З повідомлень ShipStaticData беремо назву, IMO, тип, порт призначення
    та ETA, який ввів екіпаж.

Окремий запуск для накопичення історії:
    python -m app.aisstream
Ключ береться з backend/.env → AISSTREAM_API_KEY=...
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from datetime import datetime, timezone

from . import db
from .config import settings

log = logging.getLogger("seaway.aisstream")
URL = "wss://stream.aisstream.io/v0/stream"
MIN_INTERVAL_S = 120      # зберігаємо позицію судна не частіше, ніж раз на 2 хв
FLUSH_EVERY_S = 5

# [[lat_min, lon_min], [lat_max, lon_max]]
BALTIC_BOX = [[53.8, 13.0], [56.0, 20.5]]
ROUTE_BOXES = [
    [[53.8, 9.0], [58.5, 13.0]],      # данські протоки, Каттегат
    [[49.0, -6.0], [54.5, 9.0]],      # Ла-Манш, Північне море, Роттердам
    [[35.0, -7.5], [37.0, -4.5]],     # Гібралтар
    [[27.0, 32.0], [31.8, 34.5]],     # Суецький канал
    [[11.0, 42.5], [14.5, 46.5]],     # Баб-ель-Мандеб, Аден
    [[0.8, 97.5], [6.5, 104.8]],      # Сінгапур, Малаккська протока
    [[28.5, 120.5], [32.5, 123.5]],   # Шанхай
]

GDANSK_RE = re.compile(r"GDA[NŃ]SK|GDANZIG|PL\s*GDN|PLGDN|\bGDN\b", re.IGNORECASE)
SHANGHAI_RE = re.compile(r"SHANGHAI|YANGSHAN|CN\s*SHA|CNSHA|\bSHA\b", re.IGNORECASE)
# у Шанхай ідуть тисячі каботажних суден — беремо лише великі вантажні (океанські) судна
OCEAN_MIN_LENGTH_M = 200

state = {"connected": False, "messages": 0, "saved": 0, "bound_to_gdansk": 0, "bound_to_shanghai": 0,
         "last_error": None, "started": None}


def is_gdansk(destination: str | None) -> bool:
    return bool(destination and GDANSK_RE.search(destination))


def is_shanghai(destination: str | None) -> bool:
    return bool(destination and SHANGHAI_RE.search(destination)) and not is_gdansk(destination)


def tracked_destination(destination: str | None) -> str | None:
    """Код порту призначення, якщо судно йде одним із наших маршрутів."""
    if is_gdansk(destination):
        return "PLGDN"
    if is_shanghai(destination):
        return "CNSHA"
    return None


def in_box(lat: float, lon: float, box) -> bool:
    (la0, lo0), (la1, lo1) = box
    return la0 <= lat <= la1 and lo0 <= lon <= lo1


def parse_ts(meta: dict) -> float:
    raw = meta.get("time_utc", "")
    try:  # формат: 2026-12-11 14:03:22.123456789 +0000 UTC
        return datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return time.time()


def parse_ais_eta(eta: dict | None, now: float) -> float | None:
    """ETA в AIS — без року (місяць, день, година, хвилина). 0/24/60 = «не вказано»."""
    if not eta:
        return None
    mo, d, h, mi = eta.get("Month", 0), eta.get("Day", 0), eta.get("Hour", 24), eta.get("Minute", 60)
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    h = 0 if h >= 24 else h
    mi = 0 if mi >= 60 else mi
    year = datetime.fromtimestamp(now, timezone.utc).year
    for y in (year, year + 1, year - 1):
        try:
            ts = datetime(y, mo, d, h, mi, tzinfo=timezone.utc).timestamp()
        except ValueError:
            return None
        if now - 45 * 86400 <= ts <= now + 320 * 86400:
            return ts
    return None


class Ingestor:
    """Обробка повідомлень AISStream. Винесено в клас, щоб покрити тестами без мережі."""

    def __init__(self):
        self.last_saved: dict[int, float] = {}
        self.destinations: dict[int, str] = {}   # mmsi → PLGDN | CNSHA (лише ті, за якими стежимо)
        self.known: set[int] = {int(r["mmsi"]) for r in db.query("SELECT mmsi FROM vessels WHERE source='aisstream'")}
        self.buffer: list[tuple] = []
        self.last_flush = time.time()
        for r in db.query("SELECT mmsi, destination FROM vessels WHERE source='aisstream' AND destination IS NOT NULL"):
            code = tracked_destination(r["destination"])
            if code:
                self.destinations[int(r["mmsi"])] = code

    def handle(self, msg: dict) -> None:
        state["messages"] += 1
        meta = msg.get("MetaData", {})
        mmsi = meta.get("MMSI")
        if not mmsi:
            return
        mtype = msg.get("MessageType")
        if mtype == "ShipStaticData":
            self._static(mmsi, meta, msg["Message"]["ShipStaticData"])
        elif mtype == "PositionReport":
            self._position(mmsi, meta, msg["Message"]["PositionReport"])
        if time.time() - self.last_flush > FLUSH_EVERY_S:
            self.flush()

    def _static(self, mmsi: int, meta: dict, sd: dict) -> None:
        name = (sd.get("Name") or meta.get("ShipName") or "").strip()
        dest = (sd.get("Destination") or "").strip().upper() or None
        eta = parse_ais_eta(sd.get("Eta"), time.time())
        dim = sd.get("Dimension") or {}
        length = (dim.get("A") or 0) + (dim.get("B") or 0) or None
        code = tracked_destination(dest)
        ocean = (length or 0) >= OCEAN_MIN_LENGTH_M and 70 <= (sd.get("Type") or 0) <= 89
        if code == "CNSHA" and not ocean:
            code = None
        if code:
            self.destinations[mmsi] = code
        else:
            self.destinations.pop(mmsi, None)
        # у базу — лише судна наших маршрутів або ті, що вже є (бачили на Балтиці)
        if not (code or mmsi in self.known):
            return
        self.known.add(mmsi)
        db.execute(
            "INSERT INTO vessels(mmsi,imo,name,vtype,length_m,source,destination,dest_eta,ship_type) "
            "VALUES(?,?,?,?,?,'aisstream',?,?,?) "
            "ON CONFLICT(mmsi) DO UPDATE SET name=excluded.name, imo=excluded.imo, length_m=excluded.length_m, "
            "destination=excluded.destination, dest_eta=excluded.dest_eta, ship_type=excluded.ship_type, "
            "vtype=excluded.vtype",
            (mmsi, sd.get("ImoNumber") or None, name, ship_type_name(sd.get("Type")), length,
             dest, eta, sd.get("Type")),
        )

    def _position(self, mmsi: int, meta: dict, pr: dict) -> None:
        lat, lon = pr.get("Latitude"), pr.get("Longitude")
        if lat is None or lon is None:
            return
        in_baltic = in_box(lat, lon, BALTIC_BOX)
        bound = mmsi in self.destinations
        if not (in_baltic or bound):
            return  # чуже судно на маршруті — не зберігаємо
        ts = parse_ts(meta)
        if ts - self.last_saved.get(mmsi, 0) < MIN_INTERVAL_S:
            return
        self.last_saved[mmsi] = ts
        self.known.add(mmsi)
        db.execute(
            "INSERT INTO vessels(mmsi,name,source) VALUES(?,?,'aisstream') ON CONFLICT(mmsi) DO NOTHING",
            (mmsi, (meta.get("ShipName") or "").strip()),
        )
        self.buffer.append((mmsi, ts, lat, lon, pr.get("Sog"), pr.get("Cog"), pr.get("TrueHeading"),
                            pr.get("NavigationalStatus")))

    def flush(self) -> None:
        self.last_flush = time.time()
        if not self.buffer:
            return
        db.executemany(
            "INSERT INTO positions(mmsi,ts,lat,lon,sog,cog,heading,nav_status,source) "
            "VALUES(?,?,?,?,?,?,?,?,'aisstream')", self.buffer)
        state["saved"] += len(self.buffer)
        self.buffer.clear()
        state["bound_to_gdansk"] = sum(1 for d in self.destinations.values() if d == "PLGDN")
        state["bound_to_shanghai"] = sum(1 for d in self.destinations.values() if d == "CNSHA")


SHIP_TYPES = [(70, 79, "Вантажне судно"), (80, 89, "Танкер"), (60, 69, "Пасажирське судно"),
              (30, 30, "Рибальське судно"), (52, 52, "Буксир"), (36, 37, "Яхта")]


def ship_type_name(code) -> str | None:
    if not isinstance(code, int):
        return None
    for a, b, name in SHIP_TYPES:
        if a <= code <= b:
            return name
    return "Судно"


async def run_forever() -> None:
    import websockets  # імпорт тут, щоб бекенд працював і без цієї бібліотеки

    if not settings.aisstream_key:
        log.info("AISSTREAM_API_KEY не задано — живий потік вимкнено")
        return
    ing = Ingestor()
    state["started"] = time.time()
    while True:
        try:
            async with websockets.connect(URL, ping_interval=20, max_size=2**22) as ws:
                await ws.send(json.dumps({
                    "APIKey": settings.aisstream_key,
                    "BoundingBoxes": [BALTIC_BOX] + ROUTE_BOXES,
                    "FilterMessageTypes": ["PositionReport", "ShipStaticData"],
                }))
                state["connected"] = True
                state["last_error"] = None
                log.info("AISStream: підключено")
                async for raw in ws:
                    msg = json.loads(raw)
                    if "error" in msg:
                        raise RuntimeError(msg["error"])
                    ing.handle(msg)
        except asyncio.CancelledError:
            ing.flush()
            raise
        except Exception as e:  # мережа впала / неправильний ключ — перепідключення
            state["connected"] = False
            state["last_error"] = str(e)[:200]
            log.warning("AISStream: %s — перепідключення через 10 с", e)
            await asyncio.sleep(10)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    db.wait_until_ready()
    print("Запис AIS-потоку в", db.backend_name(), "(Ctrl+C — зупинити)")
    try:
        asyncio.run(run_forever())
    except KeyboardInterrupt:
        print(f"Отримано {state['messages']} повідомлень, збережено {state['saved']} позицій")
