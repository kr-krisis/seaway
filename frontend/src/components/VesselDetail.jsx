import { useState } from 'react'
import { EVENT_ICONS, IconBack, IconCheck, IconFlag, IconShip } from './Icons'
import { FLAG_NAMES, STATUS_COLORS, fmtDate, fmtDay, fmtDuration, fmtKm, fmtTime } from '../format'

const LOC = { Гданськ: 'Гданську', Шанхай: 'Шанхаї' }
const destOf = (v) => v.voyage?.destination_name || 'Гданськ'

function risk(p) {
  if (p == null) return null
  if (p < 0.3) return { cls: 'ok', text: 'Затримка малоймовірна' }
  if (p < 0.6) return { cls: 'warn', text: 'Можлива затримка' }
  return { cls: 'bad', text: 'Ймовірна затримка' }
}

function plural(n, [one, few, many]) {
  const m10 = n % 10, m100 = n % 100
  if (m10 === 1 && m100 !== 11) return one
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few
  return many
}

// Головне: коли прибуде. Решта — під «Чому така дата?»
function Arrival({ v, queue, now }) {
  const e = v.eta
  if (!e) return null
  if (e.arrived_ts) {
    return (
      <section className="arrival done">
        <div className="a-label"><IconCheck size={16} /> Вантаж уже в {LOC[destOf(v)] || destOf(v)}</div>
        <div className="a-date">{fmtDay(e.arrived_ts)}</div>
        <div className="a-sub">прибуло о {fmtTime(e.arrived_ts)}</div>
      </section>
    )
  }
  const r = risk(e.delay_prob)
  const toSha = v.voyage?.destination === 'CNSHA'
  const qn = v.source === 'aisstream'
    ? (toSha ? queue?.real_shanghai_queue : queue?.real_queue)
    : (toSha ? queue?.shanghai_queue : queue?.queue)
  const diffH = e.ais_eta_ts ? (e.eta_ts - e.ais_eta_ts) / 3600 : 0
  return (
    <section className="arrival">
      <div className="a-label">Прибуде в {destOf(v)}</div>
      <div className="a-date">{fmtDay(e.eta_ts)}</div>
      <div className="a-sub">приблизно через {fmtDuration((e.eta_ts - now) / 3600)}</div>
      {r && <div className={`risk ${r.cls}`}><i />{r.text} · {Math.round(e.delay_prob * 100)}%</div>}
      <details className="why">
        <summary>Чому така дата?</summary>
        <ul>
          {e.ais_eta_ts && (
            <li>
              Екіпаж судна вказує прибуття <b>{fmtDate(e.ais_eta_ts)}</b>.
              {Math.abs(diffH) >= 2 && <> Наша модель вважає, що судно прибуде на <b>{fmtDuration(diffH)} {diffH > 0 ? 'пізніше' : 'раніше'}</b>: вона враховує черги, погоду та стоянки в портах.</>}
            </li>
          )}
          {e.eta_lo_ts && <li>Найімовірніше прибуття — між <b>{fmtDate(e.eta_lo_ts)}</b> і <b>{fmtDate(e.eta_hi_ts)}</b>.</li>}
          {qn != null && <li>Зараз на рейді {toSha ? 'Шанхая' : 'Гданська'} {qn === 1 ? 'чекає' : 'чекають'} причалу <b>{qn} {plural(qn, ['судно', 'судна', 'суден'])}</b>{v.source === 'aisstream' ? ' (за живими даними AIS)' : ''}.</li>}
          <li>«Затримка» — прибуття пізніше дати від екіпажу більш ніж на 12 годин.</li>
        </ul>
      </details>
    </section>
  )
}

function Progress({ v }) {
  const p = v.progress
  if (!p) return null
  const real = v.source === 'aisstream'
  return (
    <section className="route">
      <div className="route-bar">
        <span className="fill" style={{ width: `${p.frac * 100}%` }} />
        <span className="ship" style={{ left: `${p.frac * 100}%` }}><IconShip size={14} /></span>
      </div>
      <div className="route-ends">
        <span><b>{real ? 'Зараз' : v.voyage?.origin_name || 'Шанхай'}</b></span>
        <span className="mid">{real ? `лишилось ${fmtKm(p.total_km - p.km)}` : `${Math.round(p.frac * 100)}% шляху · лишилось ${fmtKm(p.total_km - p.km)}`}</span>
        <span className="r"><b>{destOf(v)}</b></span>
      </div>
    </section>
  )
}

function Timeline({ events, upcoming, eta, dest, destName }) {
  const [all, setAll] = useState(false)
  const past = [...(events || [])].reverse()
  const shown = all ? past : past.slice(0, 4)
  const next = (upcoming || []).find((u) => u.zone !== dest)
  return (
    <section className="timeline">
      <h3>Що з вантажем</h3>
      <ol>
        {eta?.eta_ts && (
          <li className="future final">
            <span className="dot"><IconFlag size={14} /></span>
            <div>
              <div className="t-title">Прибуття в {destName}</div>
              <div className="t-detail">очікується {fmtDay(eta.eta_ts)}</div>
            </div>
          </li>
        )}
        {next && (
          <li className="future">
            <span className="dot" />
            <div>
              <div className="t-title">{next.kind === 'port' ? `Далі зайде в порт ${next.name}` : `Далі пройде ${next.name}`}</div>
              <div className="t-detail">ще {fmtKm(next.remaining_km)}</div>
            </div>
          </li>
        )}
        {shown.map((e, i) => {
          const Ico = EVENT_ICONS[e.type] || IconCheck
          return (
            <li key={`${e.type}-${e.ts}`} className={`past ${i === 0 ? 'latest' : ''} t-${e.type}`}>
              <span className="dot"><Ico size={14} /></span>
              <div>
                <div className="t-when">{fmtDate(e.ts)}{i === 0 ? ' · остання подія' : ''}</div>
                <div className="t-title">{e.title}</div>
                {i === 0 && e.detail && <div className="t-detail">{e.detail}</div>}
              </div>
            </li>
          )
        })}
      </ol>
      {past.length > 4 && (
        <button className="more" onClick={() => setAll((a) => !a)}>
          {all ? 'Згорнути' : `Показати всю історію (${past.length})`}
        </button>
      )}
    </section>
  )
}

export default function VesselDetail({ v, events, queue, now, onBack }) {
  if (!v) return <div className="empty">Завантаження…</div>
  const code = v.status?.code || 'unknown'
  const pos = v.position
  return (
    <div className="detail">
      <button className="back" onClick={onBack}><IconBack size={16} /> Усі судна</button>
      <header className="d-head">
        <h2>{v.name || `MMSI ${v.mmsi}`}</h2>
        {v.voyage && (
          <div className={`dir ${v.voyage.destination === 'CNSHA' ? 'rev' : ''}`}>
            {v.voyage.origin_name ? `${v.voyage.origin_name} → ` : '→ '}{destOf(v)}
          </div>
        )}
        <div className="status-pill" style={{ '--c': STATUS_COLORS[code] }}><i /> {v.status?.text}</div>
      </header>
      {v.source === 'aisstream' && (
        <div className="real-note">
          <b>Реальне судно</b> · дані AISStream · останній сигнал {v.position_age_h < 1 ? 'щойно' : `${fmtDuration(v.position_age_h)} тому`}
          {v.real?.destination_raw && <> · порт призначення в AIS: <code>{v.real.destination_raw}</code></>}
          {v.eta?.model?.includes('експериментально') && <><br />Прогноз експериментальний: модель навчена на змодельованих рейсах.</>}
          {v.real && !v.real.on_route && <><br />Судно не на маршруті Шанхай → Гданськ, тож прогноз приблизний (відстань ÷ швидкість).</>}
        </div>
      )}
      <Arrival v={v} queue={queue} now={now} />
      <Progress v={v} />
      <Timeline events={events?.events} upcoming={events?.upcoming} eta={v.eta?.eta_ts ? v.eta : null}
        dest={v.voyage?.destination || 'PLGDN'} destName={destOf(v)} />
      {pos && (
        <details className="facts">
          <summary>Дані про судно</summary>
          <dl>
            <dt>Тип</dt><dd>{v.vtype || 'Судно'}{v.length_m ? `, ${v.length_m} м` : ''}</dd>
            {FLAG_NAMES[v.flag] && (<><dt>Прапор</dt><dd>{FLAG_NAMES[v.flag]}</dd></>)}
            <dt>Швидкість</dt><dd>{((pos.sog ?? 0) * 1.852).toFixed(0)} км/год ({(pos.sog ?? 0).toFixed(1)} вуз.)</dd>
            <dt>Координати</dt><dd>{pos.lat.toFixed(3)}°, {pos.lon.toFixed(3)}°</dd>
            <dt>MMSI / IMO</dt><dd>{v.mmsi}{v.imo ? ` / ${v.imo}` : ''}</dd>
            {v.voyage?.departure_ts && (<><dt>Вийшло з порту</dt><dd>{fmtDate(v.voyage.departure_ts)} · {v.voyage.origin_name}</dd></>)}
          </dl>
        </details>
      )}
    </div>
  )
}
