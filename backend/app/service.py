"""Бізнес-логіка: демо-годинник, наповнення БД, картки суден, стрічка подій, прогноз."""
from __future__ import annotations

import time

from . import db
from .eta import predict
from .events import clean_positions, current_status, detect_events
from .features import build_features
from .aisstream import OCEAN_MIN_LENGTH_M, tracked_destination
from .geo import bearing_deg, haversine_km, knots_to_kmh
from .ports import ROUTE_BY_DEST, ROUTES, ZONE_BY_ID, ZONES, route_milestones, route_polyline
from .simulator import background_queue_positions, demo_fleet, gdansk_queue, shanghai_queue

REGEN_AFTER_S = 5 * 86400


# ----------------------------------------------------------- демо-годинник
class SimClock:
    """Час демо-режиму. speed=1 — реальний час; speed=600 — 10 хв рейсу за секунду."""

    def __init__(self, speed: float = 1.0):
        self.anchor_real = time.time()
        self.anchor_sim = self.anchor_real
        self.speed = speed

    def now(self) -> float:
        return self.anchor_sim + (time.time() - self.anchor_real) * self.speed

    def set_speed(self, speed: float) -> None:
        cur = self.now()
        self.anchor_real, self.anchor_sim, self.speed = time.time(), cur, speed

    def reset(self) -> None:
        self.anchor_real = self.anchor_sim = time.time()

    def as_dict(self) -> dict:
        return {"sim_now": self.now(), "speed": self.speed, "real_now": time.time()}


clock = SimClock()


# ----------------------------------------------------------- наповнення БД
def seed_ports() -> None:
    db.executemany(
        "INSERT INTO ports(id,name,kind,lat,lon,radius_km) VALUES(?,?,?,?,?,?) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, kind=excluded.kind, lat=excluded.lat, "
        "lon=excluded.lon, radius_km=excluded.radius_km",
        [(z.id, z.name, z.kind, z.lat, z.lon, z.radius_km) for z in ZONES],
    )


def seed_demo(force: bool = False) -> None:
    from .simulator import DEMO_FLEET

    # «підпис» флоту: якщо в коді змінився склад демо-суден — перегенеруємо
    sig = "|".join(f"{spec.mmsi}:{spec.route_id}:{where}" for spec, where in DEMO_FLEET)
    epoch = db.meta_get("demo_epoch")
    fresh = epoch and time.time() - float(epoch) < REGEN_AFTER_S and db.meta_get("demo_fleet_sig") == sig
    if not force and fresh:
        return
    now = time.time()
    db.execute("DELETE FROM positions WHERE source='demo'")
    db.execute("DELETE FROM voyages")
    db.execute("DELETE FROM vessels WHERE source='demo'")
    for v in demo_fleet(now):
        s = v.spec
        db.execute(
            "INSERT INTO vessels(mmsi,imo,name,flag,vtype,length_m,cargo,source) VALUES(?,?,?,?,?,?,?,'demo') "
            "ON CONFLICT(mmsi) DO UPDATE SET imo=excluded.imo, name=excluded.name, flag=excluded.flag, "
            "vtype=excluded.vtype, length_m=excluded.length_m, cargo=excluded.cargo, source='demo'",
            (s.mmsi, s.imo, s.name, s.flag, s.vtype, s.length_m, s.cargo),
        )
        r = ROUTES[s.route_id]
        db.execute(
            "INSERT INTO voyages(mmsi,route_id,origin,destination,departure_ts,arrival_ts) VALUES(?,?,?,?,?,?)",
            (s.mmsi, s.route_id, r["origin"], r["destination"], v.departure_ts, v.arrival_ts),
        )
        db.executemany(
            "INSERT INTO positions(mmsi,ts,lat,lon,sog,cog,heading,nav_status,ais_eta,source) "
            "VALUES(?,?,?,?,?,?,?,?,?,'demo')",
            [(p["mmsi"], p["ts"], p["lat"], p["lon"], p["sog"], p["cog"], p["cog"], p["nav_status"], p["ais_eta"])
             for p in v.positions],
        )
    db.meta_set("demo_epoch", str(now))
    db.meta_set("demo_fleet_sig", sig)
    clock.reset()


def init() -> None:
    db.wait_until_ready()
    seed_ports()
    seed_demo()


# ----------------------------------------------------------- вибірки
def _voyage(mmsi: int) -> dict | None:
    rows = db.query("SELECT * FROM voyages WHERE mmsi=? ORDER BY departure_ts DESC LIMIT 1", (mmsi,))
    return rows[0] if rows else None


def _now_for(source: str) -> float:
    return clock.now() if source == "demo" else time.time()


def positions(mmsi: int, until: float, since: float | None = None) -> list[dict]:
    if since is None:
        return db.query("SELECT * FROM positions WHERE mmsi=? AND ts<=? ORDER BY ts", (mmsi, until))
    return db.query("SELECT * FROM positions WHERE mmsi=? AND ts<=? AND ts>=? ORDER BY ts", (mmsi, until, since))


def interpolated_position(mmsi: int, now: float) -> dict | None:
    """Плавна поточна позиція: інтерполяція між двома найближчими AIS-повідомленнями."""
    a = db.query("SELECT * FROM positions WHERE mmsi=? AND ts<=? ORDER BY ts DESC LIMIT 3", (mmsi, now))
    a = clean_positions(a)
    if not a:
        return None
    a = a[-1]
    b = db.query("SELECT * FROM positions WHERE mmsi=? AND ts>? ORDER BY ts LIMIT 1", (mmsi, now))
    if not b or b[0]["ts"] - a["ts"] > 3 * 3600 or abs(b[0]["lat"] - a["lat"]) > 1:
        return a
    b = b[0]
    t = (now - a["ts"]) / (b["ts"] - a["ts"])
    p = dict(a)
    p["lat"] = a["lat"] + (b["lat"] - a["lat"]) * t
    p["lon"] = a["lon"] + (b["lon"] - a["lon"]) * t
    p["sog"] = (a["sog"] or 0) + ((b["sog"] or 0) - (a["sog"] or 0)) * t
    if (a["sog"] or 0) >= 1:
        p["cog"] = bearing_deg(a["lat"], a["lon"], b["lat"], b["lon"])
    p["ts"] = now
    return p


def vessel_row(mmsi: int) -> dict | None:
    rows = db.query("SELECT * FROM vessels WHERE mmsi=?", (mmsi,))
    return rows[0] if rows else None


def real_dest(v: dict) -> str | None:
    """Порт призначення реального судна (PLGDN / CNSHA), якщо воно йде одним із наших маршрутів."""
    code = tracked_destination(v.get("destination"))
    if code == "CNSHA":
        ocean = (v.get("length_m") or 0) >= OCEAN_MIN_LENGTH_M and 70 <= (v.get("ship_type") or 0) <= 89
        return code if ocean else None
    return code


REAL_MAX_AGE_S = 14 * 86400   # судно в океані може «мовчати» кілька днів
ON_ROUTE_KM = 200


def _real_route_ctx(pos: dict, route_id: str) -> dict:
    """Де реальне судно відносно нашого маршруту: на ньому чи ні, скільки лишилось."""
    pl = route_polyline(route_id)
    km = pl.project(pos["lat"], pos["lon"])
    lat, lon, _ = pl.point_at(km)
    off = haversine_km(lat, lon, pos["lat"], pos["lon"])
    if off <= ON_ROUTE_KM:
        return {"on_route": True, "km": km, "remaining_km": pl.length_km - km, "pl": pl}
    g = ZONE_BY_ID[ROUTES[route_id]["destination"]]
    # поза маршрутом: відстань по прямій × 1.3 (морський шлях довший за пряму)
    return {"on_route": False, "km": None, "remaining_km": haversine_km(pos["lat"], pos["lon"], g.lat, g.lon) * 1.3,
            "pl": pl}


def _real_summary(v: dict, out: dict, with_eta: bool) -> dict:
    now = time.time()
    last = db.query("SELECT * FROM positions WHERE mmsi=? ORDER BY ts DESC LIMIT 1", (v["mmsi"],))
    if not last:
        return out
    pos = last[0]
    out["position"] = pos
    out["position_age_h"] = round((now - pos["ts"]) / 3600, 1)
    recent = clean_positions(positions(v["mmsi"], now, pos["ts"] - 72 * 3600))
    dest = real_dest(v)
    out["status"] = current_status(recent or [pos], dest)
    if not dest:
        return out
    route_id = ROUTE_BY_DEST[dest]
    r = ROUTES[route_id]
    ctx = _real_route_ctx(pos, route_id)
    out["real"] = {"destination_raw": v.get("destination"), "on_route": ctx["on_route"]}
    out["voyage"] = {"route_id": route_id, "route_name": f"→ {r['destination_name']} (реальне судно)",
                     "origin": None, "destination": dest, "origin_name": None,
                     "destination_name": r["destination_name"], "departure_ts": None, "real": True}
    if ctx["on_route"]:
        total = ctx["pl"].length_km
        out["progress"] = {"km": ctx["km"], "total_km": total, "frac": ctx["km"] / total}
    if out["status"]["code"] == "delivered" or not with_eta or not recent:
        return out
    last_pt = dict(recent[-1])
    last_pt["ais_eta"] = v.get("dest_eta")
    pts = recent[:-1] + [last_pt]
    if ctx["on_route"]:
        f = build_features(pts, route_id, now, progress_km=ctx["km"], departure_ts=recent[0]["ts"])
        eta = predict(f, now)
        if eta["model"] == "LightGBM":
            eta["model"] = "LightGBM (експериментально для реальних суден)"
        if not v.get("dest_eta"):  # без ETA від екіпажу модель ненадійна — лишаємо базовий прогноз
            eta.update(eta_ts=eta["baseline_ts"], eta_lo_ts=None, eta_hi_ts=None, delay_prob=None, model="baseline")
    else:
        kn = max(8.0, recent[-1].get("sog") or 0)
        base = now + ctx["remaining_km"] / knots_to_kmh(kn) * 3600
        eta = {"eta_ts": base, "baseline_ts": base, "eta_lo_ts": None, "eta_hi_ts": None, "delay_prob": None,
               "ais_eta_ts": v.get("dest_eta"), "model": "baseline"}
    out["eta"] = eta
    return out


def vessel_summary(v: dict, with_eta: bool = True) -> dict:
    if v["source"] == "aisstream":
        out = {**v, "position": None, "voyage": None, "status": None, "eta": None, "progress": None}
        return _real_summary(v, out, with_eta)
    now = _now_for(v["source"])
    voy = _voyage(v["mmsi"]) if v["source"] == "demo" else None
    pos = interpolated_position(v["mmsi"], now)
    out = {**v, "position": pos, "voyage": None, "status": None, "eta": None, "progress": None}
    if pos is None:
        return out
    recent = clean_positions(positions(v["mmsi"], now, now - 72 * 3600))
    dest = voy["destination"] if voy else None
    status = current_status(recent or [pos], dest)
    if voy and now < voy["departure_ts"]:
        status = {"code": "loading", "text": f"Завантаження: {ZONE_BY_ID[voy['origin']].name}"}
    out["status"] = status
    if voy:
        r = ROUTES[voy["route_id"]]
        pl = route_polyline(voy["route_id"])
        km = pl.project(pos["lat"], pos["lon"]) if now >= voy["departure_ts"] else 0.0
        if status["code"] == "delivered":
            km = pl.length_km
        out["progress"] = {"km": km, "total_km": pl.length_km, "frac": km / pl.length_km}
        out["voyage"] = {
            "route_id": voy["route_id"],
            "route_name": r["name"],
            "origin": r["origin"],
            "destination": r["destination"],
            "origin_name": r["origin_name"],
            "destination_name": r["destination_name"],
            "departure_ts": voy["departure_ts"],
        }
        if with_eta and recent and status["code"] != "delivered":
            f = build_features(recent, voy["route_id"], now, progress_km=km,
                               departure_ts=voy["departure_ts"])
            if now < voy["departure_ts"]:
                f["hours_since_departure"] = 0.0
            out["eta"] = predict(f, now)
            out["eta"]["features"] = {k: (None if isinstance(val, float) and val != val else round(val, 3))
                                      for k, val in f.items()}
        elif status["code"] == "delivered":
            arrived = [e for e in detect_events(recent, dest) if e.type == "arrived"]
            out["eta"] = {"arrived_ts": arrived[-1].ts if arrived else pos["ts"], "model": None}
    return out


def real_bound_rows() -> list[dict]:
    """Реальні судна з AISStream, у яких у полі Destination вказано Гданськ."""
    since = time.time() - REAL_MAX_AGE_S
    rows = db.query(
        """SELECT v.* FROM vessels v WHERE v.source='aisstream' AND v.destination IS NOT NULL
           AND EXISTS (SELECT 1 FROM positions p WHERE p.mmsi=v.mmsi AND p.ts>=?)""", (since,))
    return [r for r in rows if real_dest(r)]


def list_real_bound() -> list[dict]:
    return sorted((vessel_summary(v) for v in real_bound_rows()),
                  key=lambda x: (x["eta"] or {}).get("eta_ts") or 9e12)


def real_bound_positions() -> list[dict]:
    out = []
    for v in real_bound_rows():
        p = db.query("SELECT lat, lon, sog, cog, ts FROM positions WHERE mmsi=? ORDER BY ts DESC LIMIT 1", (v["mmsi"],))
        if p:
            out.append({"mmsi": v["mmsi"], "name": v["name"] or f"MMSI {v['mmsi']}", **p[0], "real": True,
                        "route_id": ROUTE_BY_DEST[real_dest(v)]})
    return out


def list_vessels(q: str | None = None, source: str | None = "demo") -> list[dict]:
    sql, params = "SELECT * FROM vessels WHERE 1=1", []
    if source:
        sql += " AND source=?"
        params.append(source)
    if q:
        sql += " AND (LOWER(name) LIKE LOWER(?) OR CAST(mmsi AS TEXT) LIKE ? OR CAST(imo AS TEXT) LIKE ?)"
        params += [f"%{q}%", f"{q}%", f"{q}%"]
    sql += " ORDER BY name LIMIT 50"
    return [vessel_summary(v) for v in db.query(sql, params)]


def vessel_events(mmsi: int) -> dict:
    v = vessel_row(mmsi)
    if not v:
        return {"events": [], "upcoming": []}
    now = _now_for(v["source"])
    voy = _voyage(mmsi)
    pts = positions(mmsi, now)
    rdest = real_dest(v) if v["source"] == "aisstream" else None
    dest = voy["destination"] if voy else rdest
    evs = [e.as_dict() for e in detect_events(pts, dest)]
    upcoming = []
    if rdest and pts:
        last = clean_positions(pts[-5:])[-1]
        rid = ROUTE_BY_DEST[rdest]
        ctx = _real_route_ctx(last, rid)
        if ctx["on_route"]:
            done = {e["zone"] for e in evs if e["type"] in ("passage", "arrived")}
            upcoming = [{**m, "remaining_km": round(m["km"] - ctx["km"])} for m in route_milestones(rid)
                        if m["km"] > ctx["km"] + 20 and m["zone"] not in done]
    if voy and pts:
        pl = route_polyline(voy["route_id"])
        last = clean_positions(pts[-5:])[-1]
        km = pl.project(last["lat"], last["lon"]) if now >= voy["departure_ts"] else 0.0
        done_zones = {e["zone"] for e in evs if e["type"] in ("passage", "arrived")}
        delivered = any(e["type"] == "arrived" and e["zone"] == dest for e in evs)
        if not delivered:
            for m in route_milestones(voy["route_id"]):
                if m["km"] > km + 20 and m["zone"] not in done_zones and m["zone"] != voy["origin"]:
                    upcoming.append({**m, "remaining_km": round(m["km"] - km)})
    return {"events": evs, "upcoming": upcoming, "sim_now": now}


def vessel_track(mmsi: int, hours: float | None = None) -> list[list[float]]:
    v = vessel_row(mmsi)
    if not v:
        return []
    now = _now_for(v["source"])
    pts = clean_positions(positions(mmsi, now, now - hours * 3600 if hours else None))
    # проріджування для карти: не більше ~1500 точок
    step = max(1, len(pts) // 1500)
    coords = [[p["lon"], p["lat"]] for p in pts[::step]]
    cur = interpolated_position(mmsi, now)
    if cur:
        coords.append([cur["lon"], cur["lat"]])
    return coords


def vessel_remaining(mmsi: int) -> list[list[float]]:
    """Шлях, який судну ще лишилося пройти: від поточної позиції до порту призначення."""
    v = vessel_row(mmsi)
    if v and v["source"] == "aisstream" and real_dest(v):
        last = db.query("SELECT lat, lon FROM positions WHERE mmsi=? ORDER BY ts DESC LIMIT 1", (mmsi,))
        if not last:
            return []
        rd = real_dest(v)
        ctx = _real_route_ctx(last[0], ROUTE_BY_DEST[rd])
        g = ZONE_BY_ID[rd]
        if not ctx["on_route"]:
            return [[last[0]["lon"], last[0]["lat"]], [g.lon, g.lat]]
        pl = ctx["pl"]
        return [[last[0]["lon"], last[0]["lat"]]] + [[lon, lat] for (lat, lon), c in zip(pl.points, pl.cum_km)
                                                     if c > ctx["km"] + 1]
    voy = _voyage(mmsi) if v else None
    if not voy:
        return []
    now = _now_for(v["source"])
    cur = interpolated_position(mmsi, now)
    if not cur:
        return []
    pl = route_polyline(voy["route_id"])
    km = pl.project(cur["lat"], cur["lon"]) if now >= voy["departure_ts"] else 0.0
    if pl.length_km - km < 3:
        return []
    coords = [[cur["lon"], cur["lat"]]]
    coords += [[lon, lat] for (lat, lon), c in zip(pl.points, pl.cum_km) if c > km + 1]
    return coords


def route_geojson(route_id: str) -> dict:
    r = ROUTES[route_id]
    return {
        "type": "Feature",
        "properties": {"id": route_id, "name": r["name"]},
        "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lat, lon, _ in r["points"]]},
    }


def real_gdansk_queue(zone_id: str = "GDN_ANCH") -> int | None:
    """Реальна черга: скільки суден з AISStream за останню годину стоять на рейді порту."""
    now = time.time()
    if db.is_postgres():
        rows = db.vessels_in_zone(zone_id, now - 3600, now, "aisstream")  # PostGIS ST_DWithin
    else:
        z = ZONE_BY_ID[zone_id]
        rows = [r for r in live_vessels(3600) if z.contains(r["lat"], r["lon"])]
    if not rows and not live_vessels(3600):
        return None  # живого потоку немає — реальна черга невідома
    return sum(1 for r in rows if (r["sog"] or 0) < 1)


def gdansk_queue_info() -> dict:
    now = clock.now()
    demo_anchored = []
    if db.is_postgres():
        # просторовий запит PostGIS: хто з наших суден за останню годину стоїть у зоні рейду
        for r in db.vessels_in_zone("GDN_ANCH", now - 3600, now, "demo"):
            if (r["sog"] or 0) < 1:
                demo_anchored.append(r["name"])
    else:
        from .ports import ZONE_BY_ID

        for v in db.query("SELECT mmsi,name FROM vessels WHERE source='demo'"):
            p = interpolated_position(v["mmsi"], now)
            if p and ZONE_BY_ID["GDN_ANCH"].contains(p["lat"], p["lon"]) and (p["sog"] or 0) < 1:
                demo_anchored.append(v["name"])
    return {
        "port": "PLGDN",
        "real_queue": real_gdansk_queue(),
        "queue": gdansk_queue(now) + len(demo_anchored),
        # рейд Шанхая (для рейсів Гданськ → Шанхай)
        "shanghai_queue": shanghai_queue(now) + sum(
            1 for v in db.query("SELECT v.mmsi FROM vessels v JOIN voyages y ON y.mmsi=v.mmsi WHERE y.route_id='GDN-SHA'")
            if (p := interpolated_position(v["mmsi"], now)) and ZONE_BY_ID["SHA_ANCH"].contains(p["lat"], p["lon"])
            and (p["sog"] or 0) < 1),
        "real_shanghai_queue": real_gdansk_queue("SHA_ANCH"),
        "background": background_queue_positions(now),
        "demo_vessels": demo_anchored,
    }


def live_vessels(max_age_s: float = 1800) -> list[dict]:
    since = time.time() - max_age_s
    rows = db.query(
        """SELECT p.mmsi, p.lat, p.lon, p.sog, p.cog, p.ts, v.name FROM positions p
           JOIN (SELECT mmsi, MAX(ts) AS mts FROM positions WHERE source='aisstream' AND ts>=? GROUP BY mmsi) m
             ON p.mmsi=m.mmsi AND p.ts=m.mts
           LEFT JOIN vessels v ON v.mmsi=p.mmsi""",
        (since,),
    )
    return rows
