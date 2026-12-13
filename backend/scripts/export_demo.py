"""Експорт знімка демо-даних у JSON для статичного інтерактивного демо (seaway-demo).

Дані беруться з того самого API, що й у повному застосунку, тому демо показує
рівно те, що бачить користувач SeaWay. Час у знімку фронтенд «зсуває» до
поточного моменту, тож демо завжди виглядає свіжим.

Запуск (з папки backend):  python -m scripts.export_demo ../frontend/public/data
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["DATABASE_URL"] = ""  # окрема тимчасова SQLite, робоча база не зачіпається
os.environ["SEAWAY_DB"] = os.path.join(tempfile.mkdtemp(), "export.db")
os.environ["AISSTREAM_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def main(out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    def save(name: str, data) -> None:
        (out / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    with TestClient(app) as c:
        clock = c.get("/api/clock").json()
        vessels = [v for v in c.get("/api/vessels").json() if v["source"] == "demo"]
        save("clock", {"snapshot_ts": clock["sim_now"]})
        save("vessels", vessels)
        for name, url in [("routes", "/api/routes"), ("ports", "/api/ports"),
                          ("queue", "/api/queue/gdansk"), ("metrics", "/api/model/metrics")]:
            save(name, c.get(url).json())
        for v in vessels:
            m = v["mmsi"]
            save(f"vessel_{m}", c.get(f"/api/vessels/{m}").json())
            save(f"events_{m}", c.get(f"/api/vessels/{m}/events").json())
            save(f"track_{m}", c.get(f"/api/vessels/{m}/track").json())
            save(f"remaining_{m}", c.get(f"/api/vessels/{m}/remaining").json())
    size = sum(f.stat().st_size for f in out.glob("*.json"))
    print(f"Експортовано {len(vessels)} суден, {len(list(out.glob('*.json')))} файлів, {size / 1024:.0f} КБ → {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "../frontend/public/data")
