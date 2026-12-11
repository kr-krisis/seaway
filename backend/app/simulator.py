"""Симулятор AIS-треків для рейсу Шанхай → Гданськ.

Використовується для:
  * демо-режиму (кілька суден на різних етапах рейсу — показ без залежності
    від того, чи бачить AIS-станція судно посеред океану);
  * генерації навчального набору для моделі ETA (ml/generate_dataset.py).

Модель руху враховує речі, які стандартний AIS-ETA ігнорує:
черги на Суецький канал і на рейді Гданська, зимові шторми в Атлантиці,
мусон в Індійському океані, різну тривалість стоянок у портах.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .geo import haversine_km, knots_to_kmh
from .ports import ROUTES, ZONE_BY_ID, canal_range_km, route_marks_km, route_polyline

STEP_S = 20 * 60  # крок AIS-повідомлень: 20 хвилин


# ------------------------------------------------------ «зовнішній світ»
def _daily_noise(day: int, seed: int) -> float:
    return random.Random(day * 7919 + seed * 104729).random()


def _smooth_noise(ts: float, seed: int) -> float:
    """Гладкий шум у [0,1], що змінюється протягом доби."""
    d = ts / 86400.0
    d0 = math.floor(d)
    t = d - d0
    t = t * t * (3 - 2 * t)
    return _daily_noise(d0, seed) * (1 - t) + _daily_noise(d0 + 1, seed) * t


def gdansk_queue(ts: float) -> int:
    """Кількість суден, що чекають на рейді Гданська (сезонність + шум)."""
    doy = datetime.fromtimestamp(ts, timezone.utc).timetuple().tm_yday
    seasonal = math.sin(2 * math.pi * (doy - 250) / 365)  # пік — восени/взимку
    v = 4.0 + 2.5 * seasonal + 7.0 * (_smooth_noise(ts, 1) - 0.4)
    return max(0, round(v))


def shanghai_queue(ts: float) -> int:
    """Черга на рейді Шанхая: пік — перед китайським Новим роком (січень–лютий)."""
    doy = datetime.fromtimestamp(ts, timezone.utc).timetuple().tm_yday
    peak = 2.5 if doy < 50 or doy > 340 else 0.0
    v = 3.0 + peak + 6.0 * (_smooth_noise(ts, 3) - 0.4)
    return max(0, round(v))


def dest_queue(route_id: str, ts: float) -> int:
    return shanghai_queue(ts) if ROUTES[route_id]["destination"] == "CNSHA" else gdansk_queue(ts)


def suez_queue(ts: float) -> int:
    v = 6.0 + 9.0 * (_smooth_noise(ts, 2) - 0.35)
    return max(0, round(v))


def weather_factor(lat: float, lon: float, ts: float, rough: float) -> float:
    """Множник швидкості через погоду. rough — «невдачливість» рейсу 0..1."""
    month = datetime.fromtimestamp(ts, timezone.utc).month
    f = 1.0
    north_atlantic = (lat > 36 and lon < 9) and not (lat > 54.5 and lon > 9)
    if north_atlantic and month in (11, 12, 1, 2, 3):
        f *= 0.95 - 0.12 * rough
    if 0 < lat < 20 and 55 < lon < 95 and month in (6, 7, 8, 9):  # південно-західний мусон
        f *= 0.96 - 0.08 * rough
    return f


# ------------------------------------------------------------ рейс
@dataclass
class VesselSpec:
    mmsi: int
    name: str
    imo: int
    flag: str
    vtype: str = "Контейнеровоз"
    length_m: int = 300
    cargo: str = "Контейнери (TEU)"
    route_id: str = "SHA-GDN"


@dataclass
class SimVoyage:
    spec: VesselSpec
    departure_ts: float          # момент виходу з порту відправлення
    positions: list[dict] = field(default_factory=list)
    arrival_ts: float = 0.0      # фактичне прибуття до причалу Гданська
    stops: list[dict] = field(default_factory=list)
    params: dict = field(default_factory=dict)


NOMINAL_STOPS_H = {"port": {"SGSIN": 14.0, "NLRTM": 24.0}, "canal": 14.0, "queue": 10.0}


def simulate_voyage(
    spec: VesselSpec,
    departure_ts: float,
    seed: int,
    *,
    noise: bool = True,
    loading_hours: float | None = None,
    berth_hours: float = 18.0,
) -> SimVoyage:
    """Згенерувати повний трек рейсу: стоянка в порту відправлення → проміжні зупинки → причал призначення."""
    rng = random.Random(seed)
    route = ROUTES[spec.route_id]
    pl = route_polyline(spec.route_id)
    marks = route_marks_km(spec.route_id)
    total_km = pl.length_km

    base_kn = rng.uniform(14.0, 17.5)
    rough = rng.random()
    canal_start, canal_end = canal_range_km(spec.route_id)
    stops_plan = route["stops"]
    params = {"base_kn": base_kn, "rough": rough}

    positions: list[dict] = []
    stops: list[dict] = []

    def nominal_eta(from_km: float, t: float) -> float:
        """ETA, який капітан вводить в AIS: відстань / крейсерська швидкість + типові стоянки."""
        h = (total_km - from_km) / knots_to_kmh(base_kn - 0.6)
        for tag, kind in stops_plan:
            if marks[tag] > from_km + 1:
                h += NOMINAL_STOPS_H["port"][tag] if kind == "port" else NOMINAL_STOPS_H[kind]
        return t + h * 3600

    ais_eta = nominal_eta(0, departure_ts)

    def emit(t, lat, lon, sog, cog, status, km):
        positions.append(
            {
                "mmsi": spec.mmsi,
                "ts": t,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "sog": round(max(0.0, sog), 1),
                "cog": round(cog % 360, 1),
                "nav_status": status,
                "ais_eta": ais_eta,
                "km": km,
            }
        )

    def stay(t0: float, hours: float, km: float, status: int, tag: str) -> float:
        lat, lon, cog = pl.point_at(km)
        z = ZONE_BY_ID[tag]
        if z.kind == "anchorage":  # якірна стоянка — трохи в стороні від фарватеру
            lat += rng.uniform(-0.04, 0.04)
            lon += rng.uniform(-0.06, 0.06)
        t = t0
        end = t0 + hours * 3600
        stops.append({"zone": tag, "start": t0, "end": end, "hours": hours})
        while t < end:
            jl = rng.gauss(0, 0.0006) if noise else 0
            jo = rng.gauss(0, 0.0008) if noise else 0
            emit(t, lat + jl, lon + jo, abs(rng.gauss(0, 0.15)) if noise else 0.0, cog + rng.uniform(-40, 40), status, km)
            t += STEP_S
        return end

    # 1) завантаження в порту відправлення
    lh = loading_hours if loading_hours is not None else rng.uniform(14, 30)
    t = stay(departure_ts - lh * 3600, lh, 0.0, 5, route["origin"])
    t = departure_ts

    port_hours = {"SGSIN": (8, 20), "NLRTM": (12, 36)}
    durations = {
        "port": lambda tag, t: rng.uniform(*port_hours[tag]),
        "canal": lambda tag, t: 3 + suez_queue(t) * rng.uniform(1.2, 2.4),
        "queue": lambda tag, t: dest_queue(spec.route_id, t) * rng.uniform(2.6, 4.6),
    }
    stop_plan = [(tag, kind, 5 if kind == "port" else 1) for tag, kind in stops_plan]
    # прогалина AIS — в Індійському океані, між Сінгапуром і Червоним морем
    lo_km, hi_km = sorted((marks["SGSIN"], marks[route["canal_anchorage"]]))
    gap_at = rng.uniform(lo_km + 1500, hi_km - 2500) if noise and rng.random() < 0.6 else None
    gap_h = rng.uniform(5, 12)
    gap_until = None

    km = 0.0
    dest = route["destination"]
    for tag, kind, status in stop_plan + [(dest, None, 5)]:
        target = marks[tag]
        while km < target:
            lat, lon, cog = pl.point_at(km)
            kn = base_kn * weather_factor(lat, lon, t, rough)
            if canal_start <= km <= canal_end:
                kn = 7.8
            # протоки — повільніше, підхід до зупинки — ще повільніше
            for z in (ZONE_BY_ID["MALACCA"], ZONE_BY_ID["DOVER"], ZONE_BY_ID["BELT"], ZONE_BY_ID["GIB"]):
                if z.contains(lat, lon):
                    kn *= 0.82
            dist_to_stop = target - km
            if dist_to_stop < 40:
                kn = min(kn, 6 + dist_to_stop / 6)
            if km < 30:
                kn = min(kn, 6 + km / 5)
            if noise:
                kn += rng.gauss(0, 0.4)
            kn = max(kn, 3.0)
            # прогалина в AIS (немає супутникового покриття)
            if gap_at is not None and gap_until is None and km >= gap_at:
                gap_until = t + gap_h * 3600
            silent = gap_until is not None and t < gap_until
            if not silent:
                emit(t, lat, lon, kn + (rng.gauss(0, 0.2) if noise else 0), cog, 0, km)
            km = min(target, km + knots_to_kmh(kn) * STEP_S / 3600)
            t += STEP_S
        if tag == dest:
            arrival = t
            stay(t, berth_hours, km, 5, dest)
            break
        hours = durations[kind](tag, t)
        if hours > 0.3:
            t = stay(t, hours, km, status, tag)
        if kind == "port":
            ais_eta = nominal_eta(km, t)  # капітан оновлює ETA після виходу з порту

    # «биті» повідомлення — для перевірки фільтрації
    if noise:
        for _ in range(rng.randint(0, 2)):
            if len(positions) > 10:
                p = dict(rng.choice(positions[5:-5]))
                p["ts"] += 37
                p["lat"] = min(89.9, p["lat"] + rng.uniform(3, 8))
                positions.append(p)
        positions.sort(key=lambda p: p["ts"])

    return SimVoyage(spec, departure_ts, positions, arrival, stops, params)


# ------------------------------------------------------------ демо-флот
DEMO_FLEET = [
    # (специфікація, де судно має бути «зараз»): число — скільки діб тому вийшло з Шанхаю,
    # (зона, частка) — судно зараз у цій зупинці (0.3 = пройшло 30% стоянки)
    (VesselSpec(636092811, "AMBER HORIZON", 9811000, "LR", length_m=366), ("GDN_ANCH", 0.55)),
    (VesselSpec(538007712, "DNIPRO TRADER", 9784530, "MH", length_m=300), 27.5),
    (VesselSpec(477310590, "PEARL OF ODESA", 9702114, "HK", length_m=334), ("SUEZ_ANCH", 0.35)),
    (VesselSpec(636021944, "BALTIC STAR", 9845221, "LR", length_m=294), 10.5),
    (VesselSpec(353140077, "NORTHERN WAVE", 9876003, "PA", length_m=275), 3.2),
    (VesselSpec(255806120, "LVIV EXPRESS", 9690437, "PT", length_m=260), -0.4),
    (VesselSpec(518998001, "KYIV BRIDGE", 9733120, "CK", length_m=250), 40.0),
    # зворотний напрямок: Гданськ → Шанхай
    (VesselSpec(636094410, "VISTULA PEARL", 9812334, "LR", length_m=330, route_id="GDN-SHA"), 6.5),
    (VesselSpec(538009921, "ODESA DAWN", 9790115, "MH", length_m=300, route_id="GDN-SHA"), ("PSD_ANCH", 0.4)),
    (VesselSpec(477318802, "CARPATHIA", 9741207, "HK", length_m=366, route_id="GDN-SHA"), 23.0),
    (VesselSpec(255806771, "POLESIE", 9688410, "PT", length_m=294, route_id="GDN-SHA"), ("SHA_ANCH", 0.5)),
]


def demo_fleet(now_ts: float, seed: int = 2026) -> list[SimVoyage]:
    out = []
    for i, (spec, where) in enumerate(DEMO_FLEET):
        s = seed + i * 31
        if isinstance(where, tuple):
            zone, frac = where
            probe = simulate_voyage(spec, 0.0, s)
            st = next(x for x in probe.stops if x["zone"] == zone)
            days_ago = (st["start"] + frac * (st["end"] - st["start"])) / 86400
        else:
            days_ago = where
        dep = now_ts - days_ago * 86400
        out.append(simulate_voyage(spec, dep, s, loading_hours=26 if days_ago < 0 else None))
    return out


def background_queue_positions(ts: float) -> list[dict]:
    """Фонові судна на рейді Гданська — для візуалізації черги."""
    n = gdansk_queue(ts)
    z = ZONE_BY_ID["GDN_ANCH"]
    rng = random.Random(int(ts // 86400))
    pts = []
    for i in range(n):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(0.15, 0.85) * z.radius_km
        dlat = r * math.cos(a) / 111.0
        dlon = r * math.sin(a) / (111.0 * math.cos(math.radians(z.lat)))
        pts.append({"lat": round(z.lat + dlat, 4), "lon": round(z.lon + dlon, 4), "id": f"Q{i}"})
    return pts


def km_to_hours(km: float, kn: float) -> float:
    return km / knots_to_kmh(kn)


__all__ = [
    "VesselSpec",
    "SimVoyage",
    "simulate_voyage",
    "demo_fleet",
    "gdansk_queue",
    "shanghai_queue",
    "dest_queue",
    "suez_queue",
    "background_queue_positions",
    "haversine_km",
]
