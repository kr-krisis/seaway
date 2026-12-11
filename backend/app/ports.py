"""Довідник портів, геозон і маршруту Шанхай → Гданськ.

Координати портів узгоджені з World Port Index; геозони — спрощені кола.
"""
from __future__ import annotations

from .geo import Polyline, Zone

# ---------------------------------------------------------------- геозони
ZONES: list[Zone] = [
    # порти
    Zone("CNSHA", "Шанхай (Яншань)", "port", 30.62, 122.07, 25),
    Zone("SGSIN", "Сінгапур", "port", 1.24, 103.84, 25),
    Zone("NLRTM", "Роттердам", "port", 51.95, 4.05, 22),
    Zone("PLGDN", "Гданськ", "port", 54.40, 18.68, 9),
    Zone("EGPSD", "Порт-Саїд", "port", 31.26, 32.31, 6),
    # якірні стоянки
    Zone("SUEZ_ANCH", "рейд Суецу", "anchorage", 29.80, 32.56, 15),
    Zone("GDN_ANCH", "рейд Гданська", "anchorage", 54.56, 18.86, 12),
    Zone("PSD_ANCH", "рейд Порт-Саїда", "anchorage", 31.55, 32.27, 12),
    Zone("SHA_ANCH", "рейд Шанхая", "anchorage", 30.0, 122.75, 15),
    # протоки й канали (події «пройшло …»)
    Zone("TAIWAN", "Тайванську протоку", "passage", 24.4, 119.6, 120),
    Zone("MALACCA", "Малаккську протоку", "passage", 3.6, 100.4, 230),
    Zone("BAB", "Баб-ель-Мандебську протоку", "passage", 12.6, 43.35, 60),
    Zone("SUEZ", "Суецький канал", "passage", 30.55, 32.34, 45),
    Zone("GIB", "Гібралтарську протоку", "passage", 35.95, -5.6, 45),
    Zone("DOVER", "протоку Па-де-Кале", "passage", 51.0, 1.45, 45),
    Zone("BELT", "Великий Бельт", "passage", 55.3, 10.95, 50),
]
ZONE_BY_ID = {z.id: z for z in ZONES}

# Райони моря для людських підписів («у відкритому морі: …»)
SEA_AREAS = [
    # (назва, lat_min, lat_max, lon_min, lon_max)
    ("Східнокитайське море", 25, 33, 119, 128),
    ("Південнокитайське море", 2, 25, 104, 121),
    ("Андаманське море", 5, 15, 92, 99),
    ("Індійський океан", -10, 25, 50, 92),
    ("Аденська затока", 10.5, 15, 43, 51.5),
    ("Червоне море", 12.5, 29.5, 32, 43.5),
    ("Середземне море", 30, 44, -5.4, 36),
    ("Атлантичний океан", 35, 48, -20, -5.4),
    ("Біскайська затока", 43, 48.5, -10, -1),
    ("Ла-Манш", 48.5, 51.2, -6, 2),
    ("Північне море", 51.2, 58, -2, 8.5),
    ("Каттегат / данські протоки", 54.5, 58, 8.5, 12.8),
    ("Балтійське море", 53.5, 60, 12.8, 24),
]


def sea_area(lat: float, lon: float) -> str:
    for name, la0, la1, lo0, lo1 in SEA_AREAS:
        if la0 <= lat <= la1 and lo0 <= lon <= lo1:
            return name
    return "відкрите море"


# ------------------------------------------------------------- маршрут
# Кожна точка: (lat, lon, мітка). Мітка — ідентифікатор зупинки, де вона буде.
ROUTE_SHA_GDN: list[tuple[float, float, str | None]] = [
    (30.62, 122.07, "CNSHA"),
    (30.0, 122.75, None),
    (27.5, 121.6, None),
    (24.5, 119.7, None),       # Тайванська протока
    (22.3, 117.2, None),
    (18.0, 113.5, None),
    (12.0, 110.5, None),
    (6.0, 106.0, None),
    (2.0, 104.9, None),
    (1.24, 103.84, "SGSIN"),   # Сінгапур
    (1.9, 102.3, None),
    (2.9, 100.9, None),        # Малаккська протока
    (4.2, 99.4, None),
    (5.9, 97.6, None),
    (6.1, 94.0, None),
    (5.7, 86.0, None),
    (5.6, 80.6, None),         # південь Шрі-Ланки
    (7.6, 72.0, None),
    (11.0, 60.0, None),
    (12.4, 51.0, None),
    (12.4, 45.5, None),        # Аденська затока
    (12.6, 43.35, None),       # Баб-ель-Мандеб
    (14.4, 42.2, None),
    (19.5, 38.9, None),
    (24.0, 36.2, None),
    (27.4, 33.95, None),
    (29.3, 32.65, None),
    (29.80, 32.56, "SUEZ_ANCH"),  # черга на Суецький канал
    (30.05, 32.56, None),
    (30.45, 32.35, None),      # Великі Гіркі озера
    (30.95, 32.31, None),
    (31.26, 32.31, None),      # Порт-Саїд
    (31.7, 32.2, None),
    (33.2, 27.5, None),
    (34.8, 22.0, None),
    (36.3, 16.5, None),
    (37.45, 11.3, None),       # Сицилійська протока
    (37.7, 8.0, None),
    (37.0, 1.5, None),
    (36.1, -3.5, None),
    (35.95, -5.6, None),       # Гібралтар
    (36.1, -7.2, None),
    (36.8, -9.6, None),
    (39.5, -10.0, None),
    (43.2, -9.8, None),        # мис Фіністерре
    (46.0, -7.0, None),
    (48.5, -5.6, None),        # Уессан
    (49.8, -2.2, None),
    (50.6, 0.4, None),
    (51.0, 1.45, None),        # Дувр
    (51.6, 2.5, None),
    (51.98, 3.6, None),
    (51.95, 4.05, "NLRTM"),    # Роттердам
    (52.1, 3.7, None),
    (53.4, 4.4, None),
    (54.2, 6.3, None),
    (55.6, 7.3, None),
    (57.2, 8.0, None),
    (57.85, 10.6, None),       # Скаген
    (57.2, 11.45, None),
    (56.3, 11.4, None),
    (55.65, 10.95, None),
    (55.3, 10.95, None),       # Великий Бельт
    (54.75, 11.0, None),
    (54.5, 12.2, None),
    (54.75, 13.6, None),
    (55.0, 15.3, None),
    (54.95, 17.2, None),
    (54.75, 18.5, None),
    (54.56, 18.86, "GDN_ANCH"),  # рейд Гданська
    (54.45, 18.72, None),
    (54.40, 18.68, "PLGDN"),
]

def _reverse_route() -> list[tuple[float, float, str | None]]:
    """Гданськ → Шанхай: ті самі точки у зворотному порядку.
    Черга на Суецький канал — з північного боку (рейд Порт-Саїда), черга в кінці — на рейді Шанхая."""
    pts = []
    for lat, lon, tag in reversed(ROUTE_SHA_GDN):
        if tag == "SUEZ_ANCH":
            tag = None
        if (lat, lon) == (31.7, 32.2):
            pts.append((lat, lon, None))
            pts.append((31.55, 32.27, "PSD_ANCH"))
            continue
        if (lat, lon) == (30.0, 122.75):
            tag = "SHA_ANCH"
        pts.append((lat, lon, tag))
    return pts


ROUTE_GDN_SHA = _reverse_route()

# stops: проміжні зупинки по порядку — (мітка, тип): port — захід у порт,
# canal — черга на Суецький канал, queue — черга на рейді порту призначення
ROUTES = {
    "SHA-GDN": {
        "id": "SHA-GDN",
        "name": "Шанхай → Гданськ",
        "origin": "CNSHA",
        "destination": "PLGDN",
        "origin_name": "Шанхай",
        "destination_name": "Гданськ",
        "dest_anchorage": "GDN_ANCH",
        "canal_anchorage": "SUEZ_ANCH",
        "stops": [("SGSIN", "port"), ("SUEZ_ANCH", "canal"), ("NLRTM", "port"), ("GDN_ANCH", "queue")],
        "points": ROUTE_SHA_GDN,
    },
    "GDN-SHA": {
        "id": "GDN-SHA",
        "name": "Гданськ → Шанхай",
        "origin": "PLGDN",
        "destination": "CNSHA",
        "origin_name": "Гданськ",
        "destination_name": "Шанхай",
        "dest_anchorage": "SHA_ANCH",
        "canal_anchorage": "PSD_ANCH",
        "stops": [("NLRTM", "port"), ("PSD_ANCH", "canal"), ("SGSIN", "port"), ("SHA_ANCH", "queue")],
        "points": ROUTE_GDN_SHA,
    },
}
ROUTE_BY_DEST = {r["destination"]: rid for rid, r in ROUTES.items()}


_PL_CACHE: dict[str, Polyline] = {}


def route_polyline(route_id: str) -> Polyline:
    if route_id not in _PL_CACHE:
        _PL_CACHE[route_id] = Polyline([(lat, lon) for lat, lon, _ in ROUTES[route_id]["points"]])
    return _PL_CACHE[route_id]


def canal_range_km(route_id: str) -> tuple[float, float]:
    """Ділянка Суецького каналу на маршруті (там судна йдуть повільно, ~8 вузлів)."""
    pl = route_polyline(route_id)
    a, b = pl.project(30.05, 32.56), pl.project(31.26, 32.31)
    return min(a, b), max(a, b)


def route_marks_km(route_id: str) -> dict[str, float]:
    """Відстань від старту до кожної мітки маршруту (порти/рейди)."""
    pl = route_polyline(route_id)
    out: dict[str, float] = {}
    for i, (_, _, tag) in enumerate(ROUTES[route_id]["points"]):
        if tag:
            out[tag] = pl.cum_km[i]
    return out


_MS_CACHE: dict[str, list[dict]] = {}


def route_milestones(route_id: str) -> list[dict]:
    """Ключові точки рейсу (порти й протоки) з відстанню від старту — для стрічки «що попереду»."""
    if route_id in _MS_CACHE:
        return _MS_CACHE[route_id]
    pl = route_polyline(route_id)
    ms: list[dict] = []
    for z in ZONES:
        if z.kind == "anchorage" or z.id == "EGPSD":  # Порт-Саїд — вхід у канал, не зупинка
            continue
        km = pl.project(z.lat, z.lon)
        lat, lon, _ = pl.point_at(km)
        from .geo import haversine_km

        if haversine_km(lat, lon, z.lat, z.lon) <= z.radius_km:
            ms.append({"zone": z.id, "name": z.name, "kind": z.kind, "km": round(km, 1)})
    ms.sort(key=lambda m: m["km"])
    _MS_CACHE[route_id] = ms
    return ms
