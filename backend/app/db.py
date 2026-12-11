"""Сховище даних: PostgreSQL + PostGIS (основний варіант, запускається в Docker).

Якщо DATABASE_URL не задано, використовується вбудована SQLite. Це резервний
режим для швидких тестів без сервера бази. SQL у проєкті написано так,
щоб він працював в обох СУБД; просторові запити (ST_DWithin) — лише PostGIS.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .config import settings

# ------------------------------------------------------------------ схеми
SCHEMA_PG = """
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS vessels (
    mmsi        BIGINT PRIMARY KEY,
    imo         BIGINT,
    name        TEXT,
    flag        TEXT,
    vtype       TEXT,
    length_m    INTEGER,
    cargo       TEXT,
    source      TEXT NOT NULL DEFAULT 'demo',         -- demo | aisstream
    destination TEXT,                                 -- порт призначення з AIS (вводить екіпаж)
    dest_eta    DOUBLE PRECISION,                     -- ETA з AIS
    ship_type   INTEGER                               -- код типу судна AIS
);

CREATE TABLE IF NOT EXISTS voyages (
    id            SERIAL PRIMARY KEY,
    mmsi          BIGINT NOT NULL REFERENCES vessels(mmsi) ON DELETE CASCADE,
    route_id      TEXT NOT NULL,
    origin        TEXT NOT NULL,
    destination   TEXT NOT NULL,
    departure_ts  DOUBLE PRECISION NOT NULL,
    arrival_ts    DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS positions (
    id          BIGSERIAL PRIMARY KEY,
    mmsi        BIGINT NOT NULL,
    ts          DOUBLE PRECISION NOT NULL,             -- Unix-час, UTC
    lat         DOUBLE PRECISION NOT NULL,
    lon         DOUBLE PRECISION NOT NULL,
    sog         DOUBLE PRECISION,                      -- швидкість, вузли
    cog         DOUBLE PRECISION,                      -- курс, градуси
    heading     DOUBLE PRECISION,
    nav_status  INTEGER,
    ais_eta     DOUBLE PRECISION,                      -- ETA, який вказав екіпаж
    source      TEXT NOT NULL DEFAULT 'demo',
    -- точка PostGIS обчислюється автоматично з lat/lon
    geom        geography(Point, 4326)
                GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography) STORED
);
CREATE INDEX IF NOT EXISTS ix_positions_mmsi_ts ON positions (mmsi, ts);
CREATE INDEX IF NOT EXISTS ix_positions_ts ON positions (ts);
CREATE INDEX IF NOT EXISTS ix_positions_geom ON positions USING GIST (geom);

CREATE TABLE IF NOT EXISTS ports (
    id          TEXT PRIMARY KEY,
    name        TEXT,
    kind        TEXT,                                  -- port | anchorage | passage
    lat         DOUBLE PRECISION,
    lon         DOUBLE PRECISION,
    radius_km   DOUBLE PRECISION,
    geom        geography(Point, 4326)
                GENERATED ALWAYS AS (ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography) STORED
);
CREATE INDEX IF NOT EXISTS ix_ports_geom ON ports USING GIST (geom);

CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS vessels (
    mmsi INTEGER PRIMARY KEY, imo INTEGER, name TEXT, flag TEXT, vtype TEXT,
    length_m INTEGER, cargo TEXT, source TEXT NOT NULL DEFAULT 'demo',
    destination TEXT, dest_eta REAL, ship_type INTEGER);
CREATE TABLE IF NOT EXISTS voyages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, mmsi INTEGER NOT NULL, route_id TEXT NOT NULL,
    origin TEXT NOT NULL, destination TEXT NOT NULL, departure_ts REAL NOT NULL, arrival_ts REAL);
CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, mmsi INTEGER NOT NULL, ts REAL NOT NULL, lat REAL NOT NULL,
    lon REAL NOT NULL, sog REAL, cog REAL, heading REAL, nav_status INTEGER, ais_eta REAL,
    source TEXT NOT NULL DEFAULT 'demo');
CREATE INDEX IF NOT EXISTS ix_positions_mmsi_ts ON positions(mmsi, ts);
CREATE INDEX IF NOT EXISTS ix_positions_ts ON positions(ts);
CREATE TABLE IF NOT EXISTS ports (
    id TEXT PRIMARY KEY, name TEXT, kind TEXT, lat REAL, lon REAL, radius_km REAL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

# колонки, додані пізніше, — для баз, створених попередньою версією
MIGRATIONS = [("destination", "TEXT"), ("dest_eta", "DOUBLE PRECISION"), ("ship_type", "INTEGER")]

_lock = threading.RLock()
_con = None


def is_postgres() -> bool:
    return settings.database_url.startswith(("postgres://", "postgresql://"))


def backend_name() -> str:
    return "PostgreSQL + PostGIS" if is_postgres() else "SQLite"


def _sql(q: str) -> str:
    # у коді плейсхолдери «?», psycopg очікує «%s»
    return q.replace("?", "%s") if is_postgres() else q


def get():
    global _con
    with _lock:
        if _con is not None:
            return _con
        if is_postgres():
            import psycopg
            from psycopg.rows import dict_row

            _con = psycopg.connect(settings.database_url, autocommit=True, row_factory=dict_row)
            _con.execute(SCHEMA_PG)
            for col, typ in MIGRATIONS:
                _con.execute(f"ALTER TABLE vessels ADD COLUMN IF NOT EXISTS {col} {typ}")
        else:
            Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
            _con = sqlite3.connect(settings.db_path, check_same_thread=False)
            _con.row_factory = sqlite3.Row
            _con.execute("PRAGMA journal_mode=WAL")
            _con.executescript(SCHEMA_SQLITE)
            have = {r[1] for r in _con.execute("PRAGMA table_info(vessels)")}
            for col, typ in MIGRATIONS:
                if col not in have:
                    _con.execute(f"ALTER TABLE vessels ADD COLUMN {col} {typ.replace('DOUBLE PRECISION', 'REAL')}")
            _con.commit()
        return _con


def wait_until_ready(attempts: int = 30) -> None:
    """У Docker база стартує кілька секунд — чекаємо, а не падаємо."""
    import time

    for i in range(attempts):
        try:
            get()
            return
        except Exception as e:  # noqa: BLE001
            if i == attempts - 1:
                raise
            print(f"База ще не готова ({e.__class__.__name__}), повтор через 2 с…")
            time.sleep(2)


def execute(sql: str, params=()) -> None:
    with _lock:
        con = get()
        con.execute(_sql(sql), params)
        if not is_postgres():
            con.commit()


def executemany(sql: str, rows) -> None:
    rows = list(rows)
    if not rows:
        return
    with _lock:
        con = get()
        if is_postgres():
            with con.cursor() as cur:
                cur.executemany(_sql(sql), rows)
        else:
            con.executemany(sql, rows)
            con.commit()


def query(sql: str, params=()) -> list[dict]:
    with _lock:
        cur = get().execute(_sql(sql), params)
        return [dict(r) for r in cur.fetchall()]


def meta_get(key: str) -> str | None:
    rows = query("SELECT value FROM meta WHERE key=?", (key,))
    return rows[0]["value"] if rows else None


def meta_set(key: str, value: str) -> None:
    execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value))


# ------------------------------------------------------- просторові запити
def vessels_in_zone(zone_id: str, since_ts: float, until_ts: float, source: str | None = None) -> list[dict]:
    """Останні позиції суден у межах геозони (порт / рейд) — запит PostGIS ST_DWithin."""
    if not is_postgres():
        return []
    return query(
        """
        SELECT DISTINCT ON (p.mmsi) p.mmsi, v.name, p.lat, p.lon, p.sog, p.ts,
               ROUND((ST_Distance(p.geom, z.geom) / 1000)::numeric, 1) AS dist_km
        FROM positions p
        JOIN ports z ON z.id = ?
        LEFT JOIN vessels v ON v.mmsi = p.mmsi
        WHERE p.ts BETWEEN ? AND ?
          AND ST_DWithin(p.geom, z.geom, z.radius_km * 1000)
          AND (CAST(? AS TEXT) IS NULL OR p.source = ?)
        ORDER BY p.mmsi, p.ts DESC
        """,
        (zone_id, since_ts, until_ts, source, source),
    )


def stats() -> dict:
    rows = query("SELECT source, COUNT(*) AS n FROM positions GROUP BY source")
    return {
        "engine": backend_name(),
        "positions": {r["source"]: int(r["n"]) for r in rows},
        "vessels": int(query("SELECT COUNT(*) AS n FROM vessels")[0]["n"]),
        "ports": int(query("SELECT COUNT(*) AS n FROM ports")[0]["n"]),
    }
