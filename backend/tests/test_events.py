"""Юніт-тести алгоритму визначення подій рейсу."""
from app.events import clean_positions, current_status, detect_events
from app.geo import haversine_km
from app.simulator import DEMO_FLEET, simulate_voyage

H = 3600


def _p(ts_h, lat, lon, sog):
    return {"ts": ts_h * H, "lat": lat, "lon": lon, "sog": sog}


def test_haversine_known_distance():
    # Гданськ — Роттердам ≈ 1000 км по прямій
    d = haversine_km(54.40, 18.68, 51.95, 4.05)
    assert 980 < d < 1020


def test_clean_drops_invalid_and_jumps():
    pts = [
        _p(0, 54.0, 15.0, 12),
        _p(1, 91.0, 15.0, 12),        # неможлива широта
        _p(1.1, 0, 0, 12),            # «нульовий острів»
        _p(1.2, 60.0, 15.0, 12),      # стрибок на 600 км за 12 хв
        _p(2, 54.2, 15.0, 12),
        _p(2, 54.2, 15.0, 12),        # дублікат
    ]
    out = clean_positions(pts)
    assert [p["lat"] for p in out] == [54.0, 54.2]


def test_port_call_detected():
    # стоїмо 5 год у Роттердамі, потім виходимо
    pts = [_p(t / 3, 51.95, 4.05, 0.1) for t in range(0, 15)]
    pts += [_p(5 + t / 3, 52.0 + t * 0.03, 3.9, 12) for t in range(1, 10)]
    evs = detect_events(pts)
    types = [e.type for e in evs]
    assert "in_port" in types and "departed" in types


def test_anchorage_outside_port():
    pts = [_p(t, 55.0, 15.0 + t * 0.1, 14) for t in range(5)]
    pts += [_p(5 + t / 2, 55.0, 15.5, 0.2) for t in range(10)]  # 5 год стоїть у морі
    pts += [_p(10 + t, 55.0, 15.6 + t * 0.1, 14) for t in range(3)]
    evs = detect_events(pts)
    assert any(e.type == "anchored" for e in evs)
    assert any(e.type == "anchor_up" for e in evs)


def test_short_stop_ignored():
    pts = [_p(t, 55.0, 15.0 + t * 0.1, 14) for t in range(5)]
    pts += [_p(5.5, 55.0, 15.45, 0.3)]  # 30 хв повільно — не зупинка
    pts += [_p(6 + t, 55.0, 15.5 + t * 0.1, 14) for t in range(3)]
    assert not any(e.type == "anchored" for e in detect_events(pts))


def test_ais_gap():
    pts = [_p(0, 10, 70, 15), _p(1, 10, 70.3, 15), _p(10, 10, 73, 15)]
    assert any(e.type == "ais_gap" for e in detect_events(pts))


def test_full_voyage_story():
    v = simulate_voyage(DEMO_FLEET[0][0], 1.765e9, seed=1)
    evs = detect_events(v.positions, "PLGDN")
    titles = " | ".join(e.title for e in evs)
    assert "Пройшло Суецький канал" in titles
    assert "Стоїть на якорі: рейд Суецу" in titles
    assert "Прибуло в порт Роттердам" in titles
    assert evs[-1].type == "arrived" and evs[-1].zone == "PLGDN"
    assert current_status(v.positions, "PLGDN")["code"] == "delivered"
    # події впорядковані за часом
    assert all(a.ts <= b.ts for a, b in zip(evs, evs[1:]))


def test_reverse_voyage_story():
    from app.simulator import VesselSpec

    v = simulate_voyage(VesselSpec(1, "REV", 1, "XX", route_id="GDN-SHA"), 1.765e9, seed=5)
    evs = detect_events(v.positions, "CNSHA")
    titles = [e.title for e in evs]
    assert titles[0] == "Завантаження в порту Гданськ"
    assert "Стоїть на якорі: рейд Порт-Саїда" in titles      # черга на Суец — з північного боку
    assert titles.index("Прибуло в порт Роттердам") < titles.index("Прибуло в порт Сінгапур")
    assert evs[-1].type == "arrived" and evs[-1].zone == "CNSHA"
