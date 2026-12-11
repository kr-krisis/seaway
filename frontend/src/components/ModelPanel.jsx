import { useEffect, useState } from 'react'
import { api } from '../api'

const pct = (x) => (x == null ? '—' : `${(x * 100).toFixed(1).replace('.', ',')}%`)
const hrs = (x) => `${Math.round(x)} год`

// Що враховує прогноз — простими словами
const FACTORS = [
  ['🧭', 'Дату прибуття, яку вказав капітан'],
  ['📍', 'Скільки ще лишилось пливти'],
  ['⚡', 'З якою швидкістю судно йде останню добу'],
  ['⚓', 'Черги на Суецький канал і біля порту'],
  ['🌊', 'Сезон: зимові шторми, мусони'],
  ['🏗️', 'Стоянки в проміжних портах'],
]

const FEATURE_NAMES = {
  ais_eta_h: 'ETA від екіпажу (AIS)', remaining_km: 'Залишкова відстань', progress_frac: 'Частка пройденого шляху',
  month: 'Місяць (сезон)', port_calls_ahead: 'Заходи в порти попереду', avg_sog_24h: 'Сер. швидкість за 24 год',
  avg_sog_6h: 'Сер. швидкість за 6 год', sog_now: 'Поточна швидкість', dest_queue: 'Черга біля порту',
  suez_queue: 'Черга на Суец', suez_ahead: 'Суец попереду', stop_hours: 'Тривалість стоянки', stopped: 'Судно стоїть',
  hours_since_departure: 'Годин у рейсі', hour: 'Година доби', at_dest_anchorage: 'На рейді порту', route_dir: 'Напрямок рейсу',
}

// 100 кружечків: скільки прогнозів зі 100 точні з точністю до доби
function HundredDots({ share }) {
  const n = Math.round(share * 100)
  return (
    <div className="dots" aria-label={`${n} зі 100`}>
      {Array.from({ length: 100 }, (_, i) => <i key={i} className={i < n ? 'hit' : ''} />)}
    </div>
  )
}

function Compare({ label, ours, theirs }) {
  return (
    <div className="cmp">
      <div className="cmp-label">{label}</div>
      <div className="cmp-row">
        <span className="who">SeaWay</span>
        <span className="track"><span className="ours" style={{ width: `${ours * 100}%` }} /></span>
        <b>{pct(ours)}</b>
      </div>
      <div className="cmp-row">
        <span className="who">Капітан</span>
        <span className="track"><span style={{ width: `${theirs * 100}%` }} /></span>
        <b className="muted">{pct(theirs)}</b>
      </div>
    </div>
  )
}

export default function ModelPanel() {
  const [m, setM] = useState(null)
  const [err, setErr] = useState(false)
  useEffect(() => {
    api.metrics().then(setM).catch(() => setErr(true))
  }, [])
  if (err) return <p className="empty">Модель ще не навчена. Запустіть <code>python -m ml.train</code>.</p>
  if (!m) return <p className="empty">Завантаження…</p>

  const rows = Object.entries(m.overall)
  const ours = rows.find(([k]) => k.startsWith('SeaWay'))[1]
  const crew = rows.find(([k]) => k.startsWith('AIS'))[1]
  const horizon = [...m.by_horizon].reverse()
  const maxH = Math.max(...horizon.map((r) => r['SeaWay (LightGBM)']))
  const hLabel = { '25–60 діб': 'за місяць', '14–25 діб': 'за 2–3 тижні', '7–14 діб': 'за тиждень', '2–7 діб': 'за кілька днів', '0–2 діб': 'за 1–2 дні' }

  return (
    <div className="model">
      <section className="trust">
        <h2>Наскільки можна довіряти даті прибуття?</h2>
        <div className="trust-big">
          <b>{Math.round(ours.within_24h * 100)}</b> зі 100
        </div>
        <p>наших прогнозів збуваються з точністю <b>до доби</b>, а {Math.round(ours.within_12h * 100)} зі 100 — з точністю до 12 годин.</p>
        <HundredDots share={ours.within_24h} />
        <div className="dots-legend"><span><i className="hit" />прогноз справдився (±1 доба)</span><span><i />помилка більше доби</span></div>
      </section>

      <section>
        <h3>Ми точніші за дату від капітана</h3>
        <p className="explain">Капітан судна сам вказує в AIS, коли планує прибути. Але він рідко враховує черги та погоду.</p>
        <Compare label="Прогноз справдився з точністю до доби" ours={ours.within_24h} theirs={crew.within_24h} />
        <Compare label="…з точністю до 12 годин" ours={ours.within_12h} theirs={crew.within_12h} />
      </section>

      <section>
        <h3>Чим ближче прибуття — тим точніше</h3>
        <p className="explain">Наскільки в середньому помиляється прогноз, якщо дивитись на нього…</p>
        <div className="horizon">
          {horizon.map((r) => (
            <div key={r.range} className="h-row">
              <span className="h-when">{hLabel[r.range] || r.range}</span>
              <span className="track"><span className="ours" style={{ width: `${(r['SeaWay (LightGBM)'] / maxH) * 100}%` }} /></span>
              <b>± {hrs(r['SeaWay (LightGBM)'])}</b>
            </div>
          ))}
        </div>
      </section>

      <section>
        <h3>Що враховує прогноз</h3>
        <ul className="factors">
          {FACTORS.map(([ico, text]) => <li key={text}><span>{ico}</span>{text}</li>)}
        </ul>
      </section>

      <details className="facts expert">
        <summary>Для фахівців: метрики й методика</summary>

        <h4>Точність на тестових рейсах</h4>
        <table className="mtable">
          <thead><tr><th>Метод</th><th>±12 год</th><th>±24 год</th><th>MAE</th><th>RMSE</th></tr></thead>
          <tbody>
            {rows.map(([name, v]) => (
              <tr key={name} className={name.startsWith('SeaWay') ? 'ours-row' : ''}>
                <td>{name}</td><td>{pct(v.within_12h)}</td><td>{pct(v.within_24h)}</td>
                <td>{v.mae_h.toFixed(1)}</td><td>{v.rmse_h.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {m.by_route && (
          <>
            <h4>MAE за напрямком, год</h4>
            <table className="mtable">
              <thead><tr><th>Маршрут</th><th>AIS</th><th>SeaWay</th></tr></thead>
              <tbody>
                {m.by_route.map((r) => (
                  <tr key={r.route}><td>{r.route}</td><td>{r['AIS-ETA (екіпаж)'].toFixed(1)}</td><td><b>{r['SeaWay (LightGBM)'].toFixed(1)}</b></td></tr>
                ))}
              </tbody>
            </table>
          </>
        )}

        <h4>Важливість ознак (gain)</h4>
        <table className="mtable">
          <tbody>
            {m.feature_importance.slice(0, 6).map((f) => (
              <tr key={f.feature}><td>{FEATURE_NAMES[f.feature] || f.feature}</td><td>{(f.share * 100).toFixed(1)}%</td></tr>
            ))}
          </tbody>
        </table>

        <h4>Методика</h4>
        <dl>
          <dt>Алгоритм</dt><dd>LightGBM: медіана + квантилі 10/90%, класифікатор затримки</dd>
          <dt>Дані</dt><dd>{m.data}</dd>
          <dt>Розділення</dt><dd>{m.split}</dd>
          <dt>Навчання</dt><dd>{m.n_train_voyages} рейсів, {m.n_train.toLocaleString('uk-UA')} знімків</dd>
          <dt>Тест</dt><dd>{m.n_test_voyages} рейсів, {m.n_test.toLocaleString('uk-UA')} знімків</dd>
          <dt>Інтервал 10–90%</dt><dd>покриває {pct(m.interval_80_coverage)} фактичних прибуттів</dd>
          <dt>Затримка &gt;12 год</dt><dd>ROC AUC = {m.delay_auc.toFixed(3)}</dd>
        </dl>
      </details>
    </div>
  )
}
