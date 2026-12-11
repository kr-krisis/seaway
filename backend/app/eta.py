"""Сервіс прогнозу: завантажує навчені моделі LightGBM і рахує ETA,
інтервал прогнозу та ймовірність затримки. Якщо моделей ще немає
(не запускали ml/train.py) — повертає базовий прогноз."""
from __future__ import annotations

import json
import math
from functools import lru_cache

import numpy as np

from .config import settings
from .features import FEATURES, baseline_hours


@lru_cache(maxsize=1)
def _models():
    try:
        import lightgbm as lgb
    except ImportError:  # pragma: no cover
        return None
    d = settings.models_dir
    names = ["eta_median", "eta_q10", "eta_q90", "delay_clf"]
    if not all((d / f"{n}.txt").exists() for n in names):
        return None
    return {n: lgb.Booster(model_file=str(d / f"{n}.txt")) for n in names}


def model_metrics() -> dict | None:
    p = settings.models_dir / "metrics.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def predict(f: dict, now: float) -> dict:
    base_h = baseline_hours(f)
    ais_h = f["ais_eta_h"]
    out = {
        "baseline_ts": now + base_h * 3600,
        "ais_eta_ts": None if (ais_h is None or math.isnan(ais_h)) else now + ais_h * 3600,
        "model": "baseline",
    }
    m = _models()
    if m is None:
        out.update(eta_ts=out["baseline_ts"], eta_lo_ts=None, eta_hi_ts=None, delay_prob=None)
        return out
    x = np.array([[f[k] for k in FEATURES]], dtype=float)
    med = max(0.0, float(m["eta_median"].predict(x)[0]))
    lo = max(0.0, float(m["eta_q10"].predict(x)[0]))
    hi = max(med, float(m["eta_q90"].predict(x)[0]))
    lo = min(lo, med)
    prob = float(m["delay_clf"].predict(x)[0])
    out.update(
        model="LightGBM",
        eta_ts=now + med * 3600,
        eta_lo_ts=now + lo * 3600,
        eta_hi_ts=now + hi * 3600,
        delay_prob=round(prob, 3),
    )
    return out
