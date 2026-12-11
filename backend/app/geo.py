"""Геометричні утиліти: відстані, курси, проєкція точки на маршрут."""
from __future__ import annotations

import math
from dataclasses import dataclass

EARTH_R_KM = 6371.0088
KM_PER_NM = 1.852


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_KM * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def knots_to_kmh(kn: float) -> float:
    return kn * KM_PER_NM


@dataclass(frozen=True)
class Zone:
    """Кругова геозона (порт, якірна стоянка, протока)."""

    id: str
    name: str
    kind: str  # port | anchorage | passage
    lat: float
    lon: float
    radius_km: float

    def contains(self, lat: float, lon: float) -> bool:
        return haversine_km(self.lat, self.lon, lat, lon) <= self.radius_km


class Polyline:
    """Маршрут як ламана з накопиченою відстанню — для проєкції позиції судна."""

    def __init__(self, points: list[tuple[float, float]]):
        self.points = points
        self.cum_km = [0.0]
        for (a_lat, a_lon), (b_lat, b_lon) in zip(points, points[1:]):
            self.cum_km.append(self.cum_km[-1] + haversine_km(a_lat, a_lon, b_lat, b_lon))

    @property
    def length_km(self) -> float:
        return self.cum_km[-1]

    def point_at(self, km: float) -> tuple[float, float, float]:
        """Точка на відстані km від початку + курс сегмента."""
        km = max(0.0, min(km, self.length_km))
        for i in range(len(self.points) - 1):
            if self.cum_km[i + 1] >= km:
                seg = self.cum_km[i + 1] - self.cum_km[i]
                t = 0.0 if seg == 0 else (km - self.cum_km[i]) / seg
                (a_lat, a_lon), (b_lat, b_lon) = self.points[i], self.points[i + 1]
                lat = a_lat + (b_lat - a_lat) * t
                lon = a_lon + (b_lon - a_lon) * t
                return lat, lon, bearing_deg(a_lat, a_lon, b_lat, b_lon)
        lat, lon = self.points[-1]
        return lat, lon, 0.0

    def project(self, lat: float, lon: float, near_km: float | None = None, window_km: float = 1500) -> float:
        """Пройдена відстань уздовж маршруту для найближчої точки маршруту.

        near_km обмежує пошук вікном навколо попереднього прогресу, щоб судно
        не «перестрибувало» на ділянку маршруту, яка проходить поруч.
        """
        best_km, best_d = 0.0, float("inf")
        coslat = math.cos(math.radians(lat))
        for i in range(len(self.points) - 1):
            if near_km is not None and (
                self.cum_km[i + 1] < near_km - window_km or self.cum_km[i] > near_km + window_km
            ):
                continue
            (a_lat, a_lon), (b_lat, b_lon) = self.points[i], self.points[i + 1]
            # локальна площинна апроксимація — достатньо для сегментів у сотні км
            ax, ay = a_lon * coslat, a_lat
            bx, by = b_lon * coslat, b_lat
            px, py = lon * coslat, lat
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
            qlat, qlon = a_lat + (b_lat - a_lat) * t, a_lon + (b_lon - a_lon) * t
            d = haversine_km(lat, lon, qlat, qlon)
            if d < best_d:
                best_d = d
                best_km = self.cum_km[i] + (self.cum_km[i + 1] - self.cum_km[i]) * t
        return best_km
