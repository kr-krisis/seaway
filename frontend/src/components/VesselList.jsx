import { STATUS_COLORS, delayLevel, fmtDay, fmtDuration } from '../format'

function Card({ v, onSelect }) {
  const code = v.status?.code || 'unknown'
  const frac = v.progress?.frac ?? null
  const dl = delayLevel(v.eta?.delay_prob)
  const real = v.source === 'aisstream'
  return (
    <li data-mmsi={v.mmsi}>
      <button className={`vcard ${real ? 'real' : ''} ${v.voyage?.destination === 'CNSHA' ? 'rev' : ''}`} onClick={() => onSelect(v.mmsi)}>
        <div className="vcard-top">
          <span className="vname">{v.name || `MMSI ${v.mmsi}`}</span>
          {real ? (
            <span className="badge real">реальне</span>
          ) : (
            v.eta?.delay_prob != null && <span className={`badge ${dl.cls}`}>ризик затримки: {dl.label.toLowerCase()}</span>
          )}
        </div>
        <div className="vstatus" style={{ '--c': STATUS_COLORS[code] }}>
          <i /> {v.status?.text || 'Немає даних'}
        </div>
        {frac != null && (
          <div className="mini-progress"><span style={{ width: `${Math.max(2, frac * 100)}%` }} /></div>
        )}
        <div className="vcard-bottom">
          <span>
            {real
              ? <>{v.voyage && <b className="to">→ {v.voyage.destination_name} · </b>}
                  {v.position_age_h != null && `сигнал ${v.position_age_h < 1 ? 'щойно' : `${fmtDuration(v.position_age_h)} тому`}`}</>
              : <b className="to">{v.voyage?.route_name}</b>}
          </span>
          <span>
            {v.eta?.arrived_ts ? `прибуло ${fmtDay(v.eta.arrived_ts)}` : v.eta?.eta_ts ? `прибуде ${fmtDay(v.eta.eta_ts)}` : ''}
          </span>
        </div>
      </button>
    </li>
  )
}

export default function VesselList({ vessels, onSelect, ais, mode }) {
  if (mode === 'real') {
    return (
      <>
        <p className="source-line">
          Справжні судна, у яких в AIS указано порт призначення — Гданськ або Шанхай.
          <span className={`src ${ais?.connected ? 'on' : ''}`}>{ais?.connected ? '● AISStream онлайн' : 'AISStream вимкнено'}</span>
        </p>
        {vessels.length ? (
          <ul className="vlist">{vessels.map((v) => <Card key={v.mmsi} v={v} onSelect={onSelect} />)}</ul>
        ) : (
          <p className="note">
            {ais?.connected
              ? 'Поки що жодного. Судно потрапить сюди, щойно передасть свій порт призначення (AIS робить це раз на ~6 хв) в одній із зон стеження.'
              : 'Додайте ключ AISStream у backend/.env, і тут з’являться справжні судна, що зараз ідуть у Гданськ або Шанхай.'}
          </p>
        )}
      </>
    )
  }
  if (!vessels.length) return <p className="empty">Нічого не знайдено. Спробуйте назву судна, MMSI або IMO.</p>
  return (
    <>
      <ul className="vlist demo-list">{vessels.map((v) => <Card key={v.mmsi} v={v} onSelect={onSelect} />)}</ul>
    </>
  )
}
