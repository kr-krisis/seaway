"""Перетворення сирих AIS-позицій на зрозумілу стрічку подій рейсу.

Алгоритм:
  1. Очищення: сортування, видалення дублікатів, неможливих координат
     і «стрибків» (швидкість між точками > 60 вузлів).
  2. Прогалини: відсутність повідомлень > 6 год → подія «сигнал AIS втрачено».
  3. Зупинки: послідовність точок зі швидкістю < 1 вузла тривалістю ≥ 2 год.
     У зоні порту → «прибуло в порт» / «вийшло з порту»,
     поза портом → «стало на якір» / «знялося з якоря».
  4. Проходи: вхід у геозону протоки/каналу і вихід з неї → «пройшло …».
"""
from __future__ import annotations

from dataclasses import dataclass

from .geo import haversine_km
from .ports import ZONES, sea_area

STOP_SOG_KN = 1.0
MIN_STOP_H = 2.0
GAP_H = 6.0
MAX_JUMP_KN = 60.0

ANCHOR_REASONS = {
    "SUEZ_ANCH": "Очікує своєї черги на прохід Суецьким каналом",
    "GDN_ANCH": "Очікує вільного причалу — черга біля порту призначення",
    "PSD_ANCH": "Очікує своєї черги на прохід Суецьким каналом",
    "SHA_ANCH": "Очікує вільного причалу — черга біля порту призначення",
}


@dataclass
class Event:
    ts: float
    type: str
    title: str
    detail: str = ""
    zone: str | None = None
    lat: float | None = None
    lon: float | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}


# ---------------------------------------------------------------- очищення
def clean_positions(positions: list[dict]) -> list[dict]:
    pts = [
        p
        for p in positions
        if p.get("lat") is not None
        and p.get("lon") is not None
        and -90 <= p["lat"] <= 90
        and -180 <= p["lon"] <= 180
        and not (p["lat"] == 0 and p["lon"] == 0)
    ]
    pts.sort(key=lambda p: p["ts"])
    out: list[dict] = []
    for p in pts:
        if out and p["ts"] == out[-1]["ts"]:
            continue
        if out:
            q = out[-1]
            dt_h = (p["ts"] - q["ts"]) / 3600
            d_km = haversine_km(q["lat"], q["lon"], p["lat"], p["lon"])
            if dt_h > 0 and d_km / dt_h / 1.852 > MAX_JUMP_KN:
                continue  # нереальний стрибок — помилкове повідомлення
        if p.get("sog") is None or p["sog"] > 102.2:  # 102.3 у AIS = «немає даних»
            p = {**p, "sog": None}
        out.append(p)
    return out


def _zone_at(lat: float, lon: float, kinds: tuple[str, ...]):
    for z in ZONES:
        if z.kind in kinds and z.contains(lat, lon):
            return z
    return None


def _is_stopped(p: dict, prev: dict | None) -> bool:
    if p.get("sog") is not None:
        return p["sog"] < STOP_SOG_KN
    if prev is None:
        return False
    dt_h = (p["ts"] - prev["ts"]) / 3600
    return dt_h > 0 and haversine_km(prev["lat"], prev["lon"], p["lat"], p["lon"]) / dt_h < 1.85


# ---------------------------------------------------------------- події
def detect_events(positions: list[dict], destination: str | None = None) -> list[Event]:
    pts = clean_positions(positions)
    if not pts:
        return []
    events: list[Event] = []

    # --- прогалини
    for a, b in zip(pts, pts[1:]):
        gap_h = (b["ts"] - a["ts"]) / 3600
        if gap_h >= GAP_H:
            events.append(
                Event(
                    a["ts"],
                    "ais_gap",
                    f"Сигнал AIS відсутній ~{gap_h:.0f} год",
                    f"{sea_area(a['lat'], a['lon'])}: поза зоною покриття берегових станцій. "
                    "Судно продовжує рух, дані відновилися автоматично.",
                    lat=a["lat"],
                    lon=a["lon"],
                )
            )

    # --- зупинки
    segments: list[tuple[int, int]] = []
    start = None
    for i, p in enumerate(pts):
        stopped = _is_stopped(p, pts[i - 1] if i else None)
        if stopped and start is None:
            start = i
        elif not stopped and start is not None:
            segments.append((start, i - 1))
            start = None
    if start is not None:
        segments.append((start, len(pts) - 1))

    last_idx = len(pts) - 1
    for s, e in segments:
        dur_h = (pts[e]["ts"] - pts[s]["ts"]) / 3600
        ongoing = e == last_idx
        if (not ongoing and dur_h < MIN_STOP_H) or (ongoing and dur_h < 0.5):
            continue
        lat = sum(p["lat"] for p in pts[s : e + 1]) / (e - s + 1)
        lon = sum(p["lon"] for p in pts[s : e + 1]) / (e - s + 1)
        port = _zone_at(lat, lon, ("port",))
        if port:
            is_dest = destination == port.id
            if s == 0:
                events.append(Event(pts[s]["ts"], "in_port", f"Завантаження в порту {port.name}",
                                    "Судно стоїть біля причалу, триває вантажна операція.", port.id, lat, lon))
            else:
                events.append(Event(
                    pts[s]["ts"], "arrived",
                    f"Прибуло в порт призначення — {port.name}" if is_dest else f"Прибуло в порт {port.name}",
                    "Судно біля причалу. Починається розвантаження." if is_dest
                    else "Проміжний захід: вантажні операції з частиною контейнерів.",
                    port.id, lat, lon))
            if not ongoing:
                events.append(Event(pts[e + 1]["ts"] if e + 1 <= last_idx else pts[e]["ts"], "departed",
                                    f"Вийшло з порту {port.name}",
                                    f"Стоянка тривала {dur_h:.0f} год.", port.id, lat, lon))
        else:
            anch = _zone_at(lat, lon, ("anchorage",))
            where = anch.name if anch else sea_area(lat, lon)
            reason = ANCHOR_REASONS.get(anch.id, "") if anch else "Зупинка поза портом."
            events.append(Event(pts[s]["ts"], "anchored", f"Стоїть на якорі: {where}", reason,
                                anch.id if anch else None, lat, lon))
            if not ongoing:
                events.append(Event(pts[e + 1]["ts"] if e + 1 <= last_idx else pts[e]["ts"], "anchor_up",
                                    "Знялося з якоря, продовжує рейс",
                                    f"Очікування тривало {dur_h:.0f} год.", anch.id if anch else None, lat, lon))

    # --- проходи проток/каналів
    for z in ZONES:
        if z.kind != "passage":
            continue
        inside = False
        entered = None
        for p in pts:
            now_in = z.contains(p["lat"], p["lon"])
            if now_in and not inside:
                entered = p["ts"]
            if inside and not now_in:
                hrs = (p["ts"] - entered) / 3600 if entered else 0
                events.append(Event(p["ts"], "passage", f"Пройшло {z.name}",
                                    f"Прохід зайняв ~{hrs:.0f} год.", z.id, p["lat"], p["lon"]))
            inside = now_in
        if inside:
            events.append(Event(entered or pts[-1]["ts"], "in_passage", f"Проходить {z.name}", "",
                                z.id, pts[-1]["lat"], pts[-1]["lon"]))

    events.sort(key=lambda ev: ev.ts)
    return events


def current_status(positions: list[dict], destination: str | None = None) -> dict:
    """Короткий статус «зараз» для картки судна."""
    pts = clean_positions(positions)
    if not pts:
        return {"code": "unknown", "text": "Немає даних"}
    p = pts[-1]
    stopped = _is_stopped(p, pts[-2] if len(pts) > 1 else None)
    port = _zone_at(p["lat"], p["lon"], ("port",))
    anch = _zone_at(p["lat"], p["lon"], ("anchorage",))
    passage = _zone_at(p["lat"], p["lon"], ("passage",))
    if stopped and port:
        if destination == port.id:
            return {"code": "delivered", "text": f"Прибуло: {port.name}"}
        never_moved = all(q.get("sog") is not None and q["sog"] < STOP_SOG_KN for q in pts)
        if never_moved:
            return {"code": "loading", "text": f"Завантаження: {port.name}"}
        return {"code": "in_port", "text": f"У порту: {port.name}"}
    if stopped:
        where = anch.name if anch else sea_area(p["lat"], p["lon"])
        return {"code": "anchored", "text": f"На якорі: {where}"}
    if passage:
        return {"code": "passage", "text": f"Проходить {passage.name}"}
    return {"code": "underway", "text": f"У дорозі: {sea_area(p['lat'], p['lon'])}"}
