"""Генерація навчального набору для моделі ETA.

Для кожного змодельованого рейсу кожні 6 годин робиться «знімок»: які ознаки
були відомі в цей момент і скільки годин фактично лишалося до прибуття.

Запуск (з папки backend):  python -m ml.generate_dataset
"""
from __future__ import annotations

import bisect
import csv
import random
from datetime import datetime, timezone
from pathlib import Path

from app.events import clean_positions
from app.features import FEATURES, baseline_hours, build_features
from app.simulator import VesselSpec, simulate_voyage

OUT = Path(__file__).parent / "data" / "dataset.csv"
N_VOYAGES = 1400
START = datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp()
END = datetime(2026, 9, 1, tzinfo=timezone.utc).timestamp()
SNAPSHOT_H = 6


def main() -> None:
    rng = random.Random(42)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["voyage", "route_id", "departure_ts", "snapshot_ts", *FEATURES, "baseline_h", "target_h", "delay_12h"])
        for v_id in range(N_VOYAGES):
            dep = rng.uniform(START, END)
            route_id = "SHA-GDN" if v_id % 2 == 0 else "GDN-SHA"   # половина рейсів — у кожен бік
            spec = VesselSpec(100000000 + v_id, f"SIM-{v_id}", 9000000 + v_id, "XX", route_id=route_id)
            voy = simulate_voyage(spec, dep, seed=v_id * 13 + 5)
            pts = clean_positions(voy.positions)
            ts_list = [p["ts"] for p in pts]
            t = dep + SNAPSHOT_H * 3600
            while t < voy.arrival_ts:
                i = bisect.bisect_right(ts_list, t)
                if i == 0:
                    t += SNAPSHOT_H * 3600
                    continue
                lo = bisect.bisect_left(ts_list, t - 72 * 3600)
                window = pts[lo:i]
                f = build_features(window, route_id, t, progress_km=pts[i - 1]["km"], departure_ts=dep)
                target = (voy.arrival_ts - t) / 3600
                delay = int(voy.arrival_ts - pts[i - 1]["ais_eta"] > 12 * 3600)
                w.writerow([v_id, route_id, round(dep), round(t), *[round(f[k], 4) for k in FEATURES],
                            round(baseline_hours(f), 3), round(target, 3), delay])
                rows += 1
                t += SNAPSHOT_H * 3600
    print(f"Збережено {rows} знімків з {N_VOYAGES} рейсів → {OUT}")


if __name__ == "__main__":
    main()
