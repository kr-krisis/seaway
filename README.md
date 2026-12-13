<p align="center"><img src="frontend/public/logo.svg" alt="SeaWay" height="64"></p>

# 📘 SeaWay

> *Вебсистема відстеження морських вантажних перевезень на маршруті Шанхай ⇄ Гданськ із прогнозуванням часу прибуття та затримок на основі даних АІС.*

Звичайні трекери на кшталт MarineTraffic показують точку на карті. SeaWay пояснює те саме зрозумілою мовою:
*«Вийшло з порту Сінгапур»*, *«Стоїть на якорі: чекає черги на Суецький канал»*, *«Прибуде в Гданськ 7 січня, ймовірна затримка 57 %»*.

🔗 **Інтерактивне демо:** https://kr-krisis.github.io/Demo-SeaWay/

---

## 👤 Автор

- **ПІБ**: Шаповал Крістіна
- **Група**: ФЕІ-23
- **Керівник**: Каськун О. Д., асистент кафедри системного проектування
- **Дата виконання**: 13.12.2026

---

## 📌 Загальна інформація

- **Тип проєкту**: Вебзастосунок (сайт) з адаптивною версією для смартфона
- **Мова програмування**: Python 3.12 (сервер, машинне навчання), JavaScript (клієнт, React)
- **Фреймворки / Бібліотеки**: FastAPI, Uvicorn, WebSocket, LightGBM, scikit-learn, pandas, NumPy, psycopg 3, React 18, Vite, MapLibre GL JS, qrcode, pytest
- **База даних**: PostgreSQL 16 + PostGIS 3.4 (у Docker); резервно — SQLite
- **Розгортання**: Docker, Docker Compose
- **Джерело даних**: AISStream.io (живий потік АІС), координати портів із World Port Index

---

## 🧠 Опис функціоналу

- 🗺️ **Карта в реальному часі**: судна, порт відправлення й призначення, пройдений шлях і майбутній маршрут (MapLibre, оновлення через WebSocket щосекунди)
- 📦 **Мої вантажі**: список суден, пошук за назвою, MMSI або IMO
- 🧾 **Картка вантажу**: дата прибуття, ризик затримки, пояснення «Чому така дата?» і смуга прогресу рейсу
- 🕓 **Стрічка подій рейсу** будується з АІС автоматично: вихід із порту, прибуття, стоянка на рейді, черга на Суецький канал, проходження проток, втрата сигналу
- 🤖 **Прогноз часу прибуття** моделлю LightGBM з інтервалом 10–90 % і окремий класифікатор ймовірності затримки (> 12 год)
- ⚓ **Черга на рейді Гданська**: скільки суден чекає причалу (просторовий запит PostGIS `ST_DWithin`)
- 📊 **Вкладка «Точність прогнозу»** простими словами для клієнта («98 зі 100 прогнозів — у межах доби») і розділ «Для фахівців» з метриками
- 🛰️ **Реальні судна** з потоку AISStream і **демо-судна** з симулятора; перемикач «Реальні судна / Демо»
- ⏩ **Прискорення часу** для демонстрації (10×, 1 год/с, 4 год/с)
- ↔️ **Обидва напрямки**: Шанхай → Гданськ (сині судна) і Гданськ → Шанхай (блакитні судна)
- 📱 **Мобільна версія**: на телефоні панель переходить у нижній «аркуш»
- ❓ **Довідка** з поясненням, як користуватися сайтом

---

## 🧱 Опис основних класів / файлів

| Клас / Файл | Призначення |
|---|---|
| `backend/app/main.py` | Точка входу сервера FastAPI: REST API, WebSocket `/ws/live`, роздача зібраного фронтенду |
| `backend/app/service.py` | Бізнес-логіка: стан суден, статуси, прогноз, демо-годинник (`SimClock`) |
| `backend/app/events.py` | Алгоритм визначення подій рейсу (стоянки, порти, протоки, прогалини сигналу) |
| `backend/app/features.py` | Обчислення 17 ознак для моделі (спільне для навчання і для API) |
| `backend/app/eta.py` | Завантаження моделей LightGBM і прогноз дати прибуття та затримки |
| `backend/app/simulator.py` | Симулятор АІС-треків: демо-флот і навчальні рейси |
| `backend/app/aisstream.py` | Клієнт живого потоку AISStream (клас `Ingestor`, фільтр суден до Гданська / Шанхая) |
| `backend/app/ports.py` | Порти, геозони (рейди, канали, протоки), маршрути Шанхай ⇄ Гданськ |
| `backend/app/db.py` | Схема БД і запити для PostgreSQL/PostGIS та SQLite |
| `backend/app/geo.py` | Геометрія: відстань гаверсинуса, відстань уздовж маршруту |
| `backend/app/config.py` | Налаштування зі змінних середовища (`.env`) |
| `backend/ml/generate_dataset.py` | Генерація навчального набору (1400 рейсів, 192 839 знімків) |
| `backend/ml/train.py` | Навчання й оцінювання моделі (розділення за часом, MAE / RMSE) |
| `backend/ml/models/` | Навчені моделі `*.txt` і `metrics.json` |
| `backend/scripts/export_demo.py` | Експорт знімка даних для статичного демо |
| `backend/tests/` | Тести pytest: алгоритм подій, API, обробка АІС-повідомлень |
| `frontend/src/App.jsx` | Головний компонент: стан застосунку, вкладки, WebSocket |
| `frontend/src/api.js` | Запити до REST API та WebSocket (у демо — читання JSON-файлів) |
| `frontend/src/components/MapView.jsx` | Карта MapLibre: судна, маршрути, мітки «Звідки / Куди» |
| `frontend/src/components/VesselList.jsx` | Список вантажів і пошук |
| `frontend/src/components/VesselDetail.jsx` | Картка вантажу, «Чому така дата?», стрічка подій |
| `frontend/src/components/ModelPanel.jsx` | Вкладка «Точність прогнозу» |
| `frontend/src/components/Help.jsx` | Вікно довідки |
| `frontend/src/components/Intro.jsx`, `Tour.jsx` | Вступний екран і покроковий тур (демо-версія) |
| `Dockerfile`, `docker-compose.yml` | Збирання образу й запуск контейнерів `seaway-db` і `seaway-app` |

---

## ▶️ Як запустити проєкт "з нуля"

### 1. Встановлення інструментів

- [Git](https://git-scm.com/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) — для запуску всього проєкту однією командою
- Для розробки без Docker додатково: **Python 3.12** і **Node.js 20+** з npm

### 2. Клонування репозиторію

```bash
git clone https://github.com/kr-krisis/seaway.git
cd seaway
```

### 3. Встановлення залежностей

У Docker залежності встановлюються автоматично під час збирання образу, тому для варіанта «усе в Docker» цей крок можна пропустити.

Для локальної розробки:

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows (PowerShell / cmd); у Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# Frontend
cd ../frontend
npm install
```

### 4. Створення `.env` файлу

Скопіюйте зразок:

```bash
cp backend/.env.example backend/.env
```

#### Для backend (`backend/.env`):

```
# База даних (PostgreSQL у Docker на порту 5433). Якщо залишити порожнім — використовується SQLite
DATABASE_URL=postgresql://seaway:seaway@localhost:5433/seaway

# Ключ з https://aisstream.io (необов'язково — без нього працює демо-режим)
AISSTREAM_API_KEY=

# Швидкість демо-годинника при старті (1 = реальний час)
SEAWAY_DEMO_SPEED=1
```

> ⚠️ Файл `.env` з ключем AISStream не потрапляє в репозиторій (`.gitignore`). Не публікуйте ключ.

### 5. Запуск

#### Варіант 1 — усе в Docker (рекомендовано)

```bash
docker compose up --build
```

- Сайт: http://localhost:8010
- Документація API (Swagger): http://localhost:8010/docs
- База даних: `localhost:5433`, БД / користувач / пароль — `seaway`

Порти 8010 і 5433 вибрано, щоб не конфліктувати з іншими проєктами на 8000 / 5432.
Зупинити: `docker compose down`. Стерти дані бази й почати з нуля: `docker compose down -v`.

#### Варіант 2 — розробка (база в Docker, код локально)

```bash
# База
docker compose up -d db

# Backend
cd backend
uvicorn app.main:app --reload --port 8010

# Frontend (у другому терміналі)
cd frontend
npm run dev
```

Відкрийте http://localhost:5180.

#### Тести

```bash
cd backend
pytest -q          # 15 тестів
```

#### Перенавчання моделі

```bash
cd backend
python -m ml.generate_dataset
python -m ml.train             # результат — ml/models/*.txt і metrics.json
```

#### Статичне демо (для QR-коду)

```bash
cd backend && python -m scripts.export_demo ../frontend/public/data
cd ../frontend && npm run build:demo     # результат — frontend/dist-demo
```

Готове демо опубліковано в окремому репозиторії [Demo-SeaWay](https://github.com/kr-krisis/Demo-SeaWay) через GitHub Pages.

---

## 🔌 API приклади

Повний список з можливістю спробувати запити — на http://localhost:8010/docs.

| Метод | Шлях | Опис |
|---|---|---|
| GET | `/api/health` | Стан системи: база, модель, потік АІС |
| GET | `/api/vessels` | Список суден зі статусом і прогнозом |
| GET | `/api/vessels/{mmsi}` | Одне судно |
| GET | `/api/vessels/{mmsi}/track` | Пройдений шлях |
| GET | `/api/vessels/{mmsi}/remaining` | Решта маршруту до порту призначення |
| GET | `/api/vessels/{mmsi}/events` | Стрічка подій рейсу |
| GET | `/api/routes`, `/api/ports` | Маршрути й геозони |
| GET | `/api/queue/gdansk` | Черга на рейді Гданська |
| GET | `/api/zones/{zone_id}/vessels` | Судна в геозоні (PostGIS `ST_DWithin`) |
| GET | `/api/model/metrics` | Метрики точності моделі |
| GET | `/api/stats` | Кількість записів у таблицях |
| GET | `/api/clock` | Демо-годинник |
| POST | `/api/demo/speed` | Змінити швидкість демо-часу |
| POST | `/api/demo/reset` | Перезапустити демо-флот |
| WS | `/ws/live` | Оновлення позицій щосекунди |

### 🩺 Стан системи

**GET /api/health**

**Response:**

```json
{
  "ok": true,
  "database": "PostgreSQL",
  "model": "LightGBM",
  "aisstream": { "connected": true, "messages": 15230, "saved": 812, "bound_to_gdansk": 4 }
}
```

---

### 🚢 Судна

**GET /api/vessels**

Отримати список суден. Фрагмент одного елемента:

```json
{
  "mmsi": 636021944,
  "name": "BALTIC STAR",
  "voyage": { "route_name": "Шанхай → Гданськ", "origin_name": "Шанхай", "destination_name": "Гданськ" },
  "status": { "code": "underway", "text": "У дорозі: Індійський океан" },
  "eta": {
    "model": "LightGBM",
    "eta_ts": 1799465187,
    "eta_lo_ts": 1799399649,
    "eta_hi_ts": 1799539600,
    "ais_eta_ts": 1799386742,
    "delay_prob": 0.601
  },
  "progress": { "km": 6379.3, "total_km": 21148.4, "frac": 0.302 }
}
```

`eta_ts` — прогноз моделі (Unix-час), `eta_lo_ts` / `eta_hi_ts` — інтервал 10–90 %, `ais_eta_ts` — дата від екіпажу, `delay_prob` — ймовірність затримки понад 12 год.

**GET /api/vessels/{mmsi}/events**

```json
{
  "events": [
    { "ts": 1793789282, "type": "in_port",  "title": "Завантаження в порту Шанхай (Яншань)", "zone": "CNSHA" },
    { "ts": 1793869163, "type": "departed", "title": "Вийшло з порту Шанхай (Яншань)", "detail": "Стоянка тривала 22 год." },
    { "ts": 1793996363, "type": "passage",  "title": "Пройшло Тайванську протоку", "detail": "Прохід зайняв ~9 год." }
  ]
}
```

---

### ⚓ Черга та демо-режим

**GET /api/queue/gdansk**

```json
{ "port": "PLGDN", "queue": 10, "shanghai_queue": 6 }
```

**POST /api/demo/speed**

```json
{ "speed": 3600 }
```

**Response:** поточний стан демо-годинника (час і швидкість).

---

## 🖱️ Інструкція для користувача

1. **Головна сторінка**: ліворуч панель, праворуч карта.
   - Вкладка `📦 Мої вантажі` показує список суден і рядок пошуку (назва, MMSI або IMO)
   - Перемикач `Реальні судна / Демо` вибирає живі дані АІС або змодельований флот
   - Кнопки `Зараз · 10× · 1г · 4г` над картою прискорюють час у демо, `↻` перезапускає демо
   - Кнопка `?` відкриває довідку

2. **Картка вантажу** відкривається натисканням на судно у списку або на карті:
   - Великий блок «Прибуде в Гданськ» показує дату прибуття, скільки лишилося і ризик затримки
   - `▸ Чому така дата?` пояснює прогноз простими словами
   - Смуга прогресу показує пройдений шлях; на карті видно мітки «Звідки» і «Куди» та майбутній маршрут
   - Розділ «Що з вантажем» — стрічка подій рейсу; `Показати всю історію / Згорнути`
   - `▸ Дані про судно` — MMSI, IMO, прапор, тип, довжина
   - `‹ Усі судна` повертає до списку

3. **Інші функції**:
   - Вкладка `📊 Точність прогнозу` пояснює, наскільки можна довіряти даті, і містить розділ «Для фахівців» з метриками
   - Колір судна на карті: сині — рейси до Гданська, блакитні — рейси до Шанхая, зелена картка — вантаж доставлено
   - На смартфоні карта вгорі, а список і картка вантажу — у панелі знизу

---

## 📷 Приклади / скриншоти

| Головна сторінка | Рейс Гданськ → Шанхай |
|---|---|
| ![Головна сторінка](screenshots/01_golovna.png) | ![Зворотний рейс](screenshots/04_zvorotnii_reis.png) |

| Картка вантажу | Стрічка подій | Точність прогнозу | Для фахівців |
|---|---|---|---|
| ![Картка вантажу](screenshots/02_kartka_vantazhu.png) | ![Стрічка подій](screenshots/03_strichka_podii.png) | ![Точність прогнозу](screenshots/06_tochnist_prohnozu.png) | ![Для фахівців](screenshots/07_dlia_fakhivtsiv.png) |

| Вантаж доставлено | Демо з QR-кодом |
|---|---|
| ![Доставлено](screenshots/05_dostavleno.png) | ![Демо](screenshots/10_demo.png) |

| Мобільна версія: список | Мобільна версія: картка |
|---|---|
| ![Мобільна: список](screenshots/08_mobile_spysok.png) | ![Мобільна: картка](screenshots/09_mobile_kartka.png) |

---

## 📈 Результати моделі

Тестові рейси (351 рейс, 47 889 знімків), розділення за часом:

| Метод | Середня похибка (MAE), год | У межах ±12 год | У межах ±24 год |
|---|---|---|---|
| Дата від екіпажу (AIS ETA) | 11,4 | 63,3 % | 88,8 % |
| Базовий (відстань / швидкість) | 65,4 | 12,3 % | 26,2 % |
| **SeaWay (LightGBM)** | **8,4** | **74,5 %** | **97,8 %** |

Класифікатор затримки: ROC AUC 0,83. Модель навчено на рейсах, змодельованих симулятором на реальній геометрії маршрутів, бо один рейс триває близько 38 діб. Скрипт `ml/train.py` дозволяє перенавчити її на реальних історичних даних АІС.

---

## 🧪 Проблеми і рішення

| Проблема | Рішення |
|---|---|
| На http://localhost:8000 відкривається інший проєкт | SeaWay працює на порту **8010**: http://localhost:8010 |
| `port is already allocated` під час `docker compose up` | Порт зайнятий іншою програмою: змініть ліву частину в `ports` у `docker-compose.yml` (наприклад, `"8011:8000"`) |
| Контейнер `seaway-db` зупиняється з помилкою | Старі дані несумісні: `docker compose down -v` і запустити знову |
| PyCharm: `Unresolved reference 'psycopg'` | Встановити залежності в інтерпретатор проєкту: `pip install -r backend/requirements.txt` |
| Немає реальних суден у списку | Не задано `AISSTREAM_API_KEY` у `backend/.env` або судна до Гданська ще не надіслали повідомлення — працює демо-режим |
| Сторінка порожня у `npm run dev` | Перевірити, що backend запущено на порту 8010 (фронтенд проксіює `/api` і `/ws` туди) |
| Карта не завантажується | Потрібен інтернет: підкладка карти береться з CARTO |
| Демо на GitHub Pages не бачить файлів | Збирати командою `npm run build:demo` (відносні шляхи `--base ./`) |

---

## 🧾 Використані джерела / література

- [FastAPI — офіційна документація](https://fastapi.tiangolo.com/)
- [PostgreSQL 16 Documentation](https://www.postgresql.org/docs/16/)
- [PostGIS Documentation](https://postgis.net/documentation/)
- [psycopg 3 Documentation](https://www.psycopg.org/psycopg3/docs/)
- [LightGBM Documentation](https://lightgbm.readthedocs.io/)
- [scikit-learn User Guide](https://scikit-learn.org/stable/user_guide.html)
- [React — офіційна документація](https://react.dev/)
- [Vite Guide](https://vite.dev/guide/)
- [MapLibre GL JS Documentation](https://maplibre.org/maplibre-gl-js/docs/)
- [Docker Compose Documentation](https://docs.docker.com/compose/)
- [AISStream.io Documentation](https://aisstream.io/documentation)
- Recommendation ITU-R M.1371-5: Technical characteristics for an automatic identification system (AIS)
- [World Port Index (NGA)](https://msi.nga.mil/Publications/WPI)
- [CARTO Basemaps](https://carto.com/basemaps/)
