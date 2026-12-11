"""Навчання й оцінка моделі прогнозу ETA (LightGBM).

* train/test розділено ЗА ЧАСОМ: рейси до 2026-01-01 — навчання, після — тест
  (випадкове розділення завищило б точність, бо знімки одного рейсу схожі).
* Порівняння трьох прогнозів за MAE і RMSE (у годинах):
    1) AIS-ETA, який вводить екіпаж;
    2) базовий прогноз «залишкова відстань / середня швидкість»;
    3) модель SeaWay (градієнтний бустинг).
* Додатково: квантильні моделі (10% і 90%) для інтервалу прогнозу
  і класифікатор «затримка > 12 год відносно AIS-ETA».

Запуск (з папки backend):  python -m ml.train
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, roc_auc_score

from app.features import FEATURES

HERE = Path(__file__).parent
DATA = HERE / "data" / "dataset.csv"
MODELS = HERE / "models"
SPLIT = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()

PARAMS = dict(n_estimators=600, learning_rate=0.05, num_leaves=63, min_child_samples=40,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.9, verbose=-1, random_state=7)


def rmse(a, b) -> float:
    return float(np.sqrt(mean_squared_error(a, b)))


def main() -> None:
    df = pd.read_csv(DATA)
    train, test = df[df.departure_ts < SPLIT], df[df.departure_ts >= SPLIT]
    print(f"train: {train.voyage.nunique()} рейсів / {len(train)} знімків; "
          f"test: {test.voyage.nunique()} рейсів / {len(test)} знімків")
    X_tr, y_tr, X_te, y_te = train[FEATURES], train.target_h, test[FEATURES], test.target_h

    reg = lgb.LGBMRegressor(objective="regression", **PARAMS).fit(X_tr, y_tr)
    q10 = lgb.LGBMRegressor(objective="quantile", alpha=0.1, **PARAMS).fit(X_tr, y_tr)
    q90 = lgb.LGBMRegressor(objective="quantile", alpha=0.9, **PARAMS).fit(X_tr, y_tr)
    clf = lgb.LGBMClassifier(**PARAMS).fit(X_tr, train.delay_12h)

    pred = reg.predict(X_te)
    lo, hi = q10.predict(X_te), q90.predict(X_te)
    proba = clf.predict_proba(X_te)[:, 1]

    methods = {
        "AIS-ETA (екіпаж)": test.ais_eta_h.values,
        "Базовий (відстань/швидкість)": test.baseline_h.values,
        "SeaWay (LightGBM)": pred,
    }
    def within(p, h):  # частка прогнозів, що відхилились від факту не більше ніж на h годин
        return float((np.abs(p - y_te.values) <= h).mean())

    overall = {name: {"mae_h": float(mean_absolute_error(y_te, p)), "rmse_h": rmse(y_te, p),
                      "within_12h": within(p, 12), "within_24h": within(p, 24),
                      # відносна похибка: похибка / час, що лишався до прибуття (не менше доби)
                      "mape": float(np.mean(np.abs(p - y_te.values) / np.maximum(y_te.values, 24)))}
               for name, p in methods.items()}

    # точність залежно від того, скільки днів лишалося до прибуття
    buckets = [(0, 2), (2, 7), (7, 14), (14, 25), (25, 60)]
    by_h = []
    for a, b in buckets:
        m = (y_te >= a * 24) & (y_te < b * 24)
        row = {"range": f"{a}–{b} діб", "n": int(m.sum())}
        for name, p in methods.items():
            row[name] = float(mean_absolute_error(y_te[m], p[m.values]))
        by_h.append(row)

    coverage = float(((y_te.values >= lo) & (y_te.values <= hi)).mean())
    by_route = []
    for rid, name in [("SHA-GDN", "Шанхай → Гданськ"), ("GDN-SHA", "Гданськ → Шанхай")]:
        m = (test.route_id == rid).values
        by_route.append({"route": name, "n": int(m.sum()),
                         **{k: float(mean_absolute_error(y_te[m], p[m])) for k, p in methods.items()}})
    importance = sorted(
        zip(FEATURES, reg.booster_.feature_importance("gain")), key=lambda x: -x[1])
    total_gain = sum(g for _, g in importance)

    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data": "синтетичні рейси Шанхай ⇄ Гданськ (симулятор SeaWay)",
        "split": "за часом: рейси до 2026-01-01 — train, після — test",
        "n_train": int(len(train)), "n_test": int(len(test)),
        "n_train_voyages": int(train.voyage.nunique()), "n_test_voyages": int(test.voyage.nunique()),
        "overall": overall,
        "by_horizon": by_h,
        "by_route": by_route,
        "interval_80_coverage": coverage,
        "delay_auc": float(roc_auc_score(test.delay_12h, proba)),
        "delay_rate_test": float(test.delay_12h.mean()),
        "feature_importance": [{"feature": f, "share": float(g / total_gain)} for f, g in importance],
    }

    MODELS.mkdir(exist_ok=True)
    reg.booster_.save_model(MODELS / "eta_median.txt")
    q10.booster_.save_model(MODELS / "eta_q10.txt")
    q90.booster_.save_model(MODELS / "eta_q90.txt")
    clf.booster_.save_model(MODELS / "delay_clf.txt")
    (MODELS / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\nПохибка прогнозу часу прибуття на тестових рейсах:")
    for name, m in overall.items():
        print(f"  {name:32s} MAE {m['mae_h']:6.1f} год  RMSE {m['rmse_h']:6.1f} год  "
              f"±12 год: {m['within_12h']:5.1%}  ±24 год: {m['within_24h']:5.1%}")
    print(f"\nІнтервал 10–90%: фактичне прибуття потрапило в нього у {coverage:.0%} випадків")
    print(f"Класифікатор затримки: ROC AUC = {metrics['delay_auc']:.3f}")
    print("\nНайважливіші ознаки:")
    for f, g in importance[:6]:
        print(f"  {f:24s} {g / total_gain:6.1%}")


if __name__ == "__main__":
    main()
