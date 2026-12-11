"""Налаштування. Значення читаються з backend/.env (див. .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = BACKEND_DIR / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


@dataclass
class Settings:
    # PostgreSQL: postgresql://user:password@host:5432/db ; порожньо — резервна SQLite
    database_url: str = os.getenv("DATABASE_URL", "")
    db_path: str = os.getenv("SEAWAY_DB", str(BACKEND_DIR / "data" / "seaway.db"))
    aisstream_key: str = os.getenv("AISSTREAM_API_KEY", "")
    demo_speed: float = float(os.getenv("SEAWAY_DEMO_SPEED", "1"))
    models_dir: Path = BACKEND_DIR / "ml" / "models"
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"


settings = Settings()
