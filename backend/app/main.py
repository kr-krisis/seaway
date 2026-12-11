"""SeaWay API.  Запуск (з папки backend):  uvicorn app.main:app --reload"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import aisstream, service
from .config import settings
from .eta import model_metrics
from .ports import ROUTES, ZONES, route_milestones

logging.basicConfig(level=logging.INFO)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    service.init()
    service.clock.set_speed(settings.demo_speed)
    task = asyncio.create_task(aisstream.run_forever())
    yield
    task.cancel()


app = FastAPI(title="SeaWay API", version="1.0", lifespan=lifespan,
              description="Відстеження морських вантажів і прогноз часу прибуття на основі AIS")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ------------------------------------------------------------------ REST
@app.get("/api/health")
def health():
    return {"ok": True, "time": time.time(), "database": service.db.backend_name(),
            "aisstream": aisstream.state, "model": "LightGBM" if model_metrics() else "baseline"}


@app.get("/api/stats")
def stats():
    """Скільки даних у базі — зручно показати на захисті."""
    return service.db.stats()


@app.get("/api/zones/{zone_id}/vessels")
def zone_vessels(zone_id: str):
    """Судна в геозоні (порт/рейд) за останню годину — просторовий запит PostGIS."""
    now = service.clock.now()
    return {"zone": zone_id, "database": service.db.backend_name(),
            "vessels": service.db.vessels_in_zone(zone_id, now - 3600, now)}


@app.get("/api/clock")
def get_clock():
    return service.clock.as_dict()


class SpeedIn(BaseModel):
    speed: float = Field(ge=0, le=20000)


@app.post("/api/demo/speed")
def set_speed(body: SpeedIn):
    service.clock.set_speed(body.speed)
    return service.clock.as_dict()


@app.post("/api/demo/reset")
def reset_demo():
    service.seed_demo(force=True)
    service.clock.set_speed(settings.demo_speed)
    return service.clock.as_dict()


@app.get("/api/vessels")
def vessels(q: str | None = Query(None, max_length=60)):
    demo = service.list_vessels(q, "demo")
    if q:  # пошук — серед усіх реальних суден
        return demo + service.list_vessels(q, "aisstream")
    return demo + service.list_real_bound()


@app.get("/api/vessels/{mmsi}")
def vessel(mmsi: int):
    v = service.vessel_row(mmsi)
    if not v:
        raise HTTPException(404, "Судно не знайдено")
    return service.vessel_summary(v)


@app.get("/api/vessels/{mmsi}/track")
def track(mmsi: int, hours: float | None = None):
    return {"type": "Feature", "properties": {"mmsi": mmsi},
            "geometry": {"type": "LineString", "coordinates": service.vessel_track(mmsi, hours)}}


@app.get("/api/vessels/{mmsi}/remaining")
def remaining(mmsi: int):
    return {"type": "Feature", "properties": {"mmsi": mmsi},
            "geometry": {"type": "LineString", "coordinates": service.vessel_remaining(mmsi)}}


@app.get("/api/vessels/{mmsi}/events")
def events(mmsi: int):
    if not service.vessel_row(mmsi):
        raise HTTPException(404, "Судно не знайдено")
    return service.vessel_events(mmsi)


@app.get("/api/routes")
def routes():
    return [{**{k: v for k, v in r.items() if k != "points"},
             "geometry": service.route_geojson(rid)["geometry"],
             "milestones": route_milestones(rid)} for rid, r in ROUTES.items()]


@app.get("/api/ports")
def ports():
    return [z.__dict__ for z in ZONES]


@app.get("/api/queue/gdansk")
def queue():
    return service.gdansk_queue_info()


@app.get("/api/live")
def live():
    return service.live_vessels()


@app.get("/api/model/metrics")
def metrics():
    m = model_metrics()
    if not m:
        raise HTTPException(404, "Модель ще не навчена: python -m ml.generate_dataset && python -m ml.train")
    return m


# ------------------------------------------------------------- WebSocket
@app.websocket("/ws/live")
async def ws_live(ws: WebSocket):
    """Раз на секунду — поточні позиції всіх суден (демо + живий потік)."""
    await ws.accept()
    tick = 0
    try:
        while True:
            now = service.clock.now()
            fleet = []
            for v in service.db.query("SELECT v.mmsi, v.name, y.route_id FROM vessels v "
                                      "LEFT JOIN voyages y ON y.mmsi = v.mmsi WHERE v.source='demo'"):
                p = service.interpolated_position(v["mmsi"], now)
                if p:
                    fleet.append({"mmsi": v["mmsi"], "name": v["name"], "lat": p["lat"], "lon": p["lon"],
                                  "sog": p["sog"], "cog": p["cog"], "route_id": v["route_id"]})
            msg = {"type": "positions", "clock": service.clock.as_dict(), "vessels": fleet}
            if tick % 10 == 0:  # живі судна з AISStream — раз на 10 с
                msg["live"] = service.live_vessels()
                msg["real"] = service.real_bound_positions()
            await ws.send_json(msg)
            tick += 1
            await asyncio.sleep(1)
    except (WebSocketDisconnect, RuntimeError):
        pass


# ---------------------------------------------- зібраний фронтенд (опційно)
if settings.frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=settings.frontend_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = settings.frontend_dist / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(settings.frontend_dist / "index.html")
