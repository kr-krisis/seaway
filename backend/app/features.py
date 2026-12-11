"""Ознаки для моделі прогнозу ETA. Одна функція — і для навчання, і для API,
щоб модель у продакшні бачила рівно ті самі ознаки, що й під час навчання."""
from __future__ import annotations

from datetime import datetime, timezone

from .geo import knots_to_kmh
from .ports import ROUTES, ZONE_BY_ID, route_marks_km, route_polyline
from .simulator import dest_queue, suez_queue

FEATURES = [
    "remaining_km",
    "progress_frac",
    "sog_now",
    "avg_sog_6h",
    "avg_sog_24h",
    "hours_since_departure",
    "stopped",
    "stop_hours",
    "port_calls_ahead",
    "suez_ahead",
    "at_dest_anchorage",
    "dest_queue",
    "suez_queue",
    "month",
    "hour",
    "ais_eta_h",
    "route_dir",       # 0 — Шанхай → Гданськ, 1 — Гданськ → Шанхай
]

_cache: dict[str, tuple] = {}


def _route(route_id: str):
    if route_id not in _cache:
        _cache[route_id] = (route_polyline(route_id), route_marks_km(route_id))
    return _cache[route_id]


def _avg_sog(pts: list[dict], now: float, hours: float) -> float:
    vals = [p["sog"] for p in pts if p["ts"] >= now - hours * 3600 and p.get("sog") is not None]
    return sum(vals) / len(vals) if vals else 0.0


def build_features(pts: list[dict], route_id: str, now: float, progress_km: float | None = None,
                   departure_ts: float | None = None) -> dict:
    """pts — очищені позиції до моменту now (за зростанням часу)."""
    pl, marks = _route(route_id)
    last = pts[-1]
    if progress_km is None:
        progress_km = pl.project(last["lat"], last["lon"])
    total = pl.length_km
    sog_now = last.get("sog") or 0.0
    stopped = sog_now < 1.0
    stop_h = 0.0
    if stopped:
        for p in reversed(pts):
            if (p.get("sog") or 0) >= 1.0:
                break
            stop_h = (now - p["ts"]) / 3600
    if departure_ts is None:
        moving = [p for p in pts if (p.get("sog") or 0) >= 1.0]
        departure_ts = moving[0]["ts"] if moving else now
    dt = datetime.fromtimestamp(now, timezone.utc)
    ais_eta = last.get("ais_eta")
    route = ROUTES[route_id]
    at_anch = ZONE_BY_ID[route["dest_anchorage"]].contains(last["lat"], last["lon"])
    canal_km = marks[route["canal_anchorage"]]
    return {
        "remaining_km": total - progress_km,
        "progress_frac": progress_km / total,
        "sog_now": sog_now,
        "avg_sog_6h": _avg_sog(pts, now, 6),
        "avg_sog_24h": _avg_sog(pts, now, 24),
        "hours_since_departure": max(0.0, (now - departure_ts) / 3600),
        "stopped": float(stopped),
        "stop_hours": stop_h,
        "port_calls_ahead": float(sum(1 for t in ("SGSIN", "NLRTM") if marks[t] > progress_km + 5)),
        "suez_ahead": float(canal_km > progress_km + 5),
        "at_dest_anchorage": float(at_anch),
        "dest_queue": float(dest_queue(route_id, now)),
        "suez_queue": float(suez_queue(now)),
        "month": float(dt.month),
        "hour": float(dt.hour),
        "ais_eta_h": (ais_eta - now) / 3600 if ais_eta else float("nan"),
        "route_dir": float(route_id == "GDN-SHA"),
    }


def baseline_hours(f: dict) -> float:
    """Базовий прогноз «відстань / швидкість» — точка відліку для порівняння."""
    kn = f["avg_sog_24h"] if f["avg_sog_24h"] >= 6 else 14.0
    return f["remaining_km"] / knots_to_kmh(kn)
