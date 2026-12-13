import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { STATIC, api, connectLive } from './api'
import MapView from './components/MapView'
import VesselList from './components/VesselList'
import VesselDetail from './components/VesselDetail'
import ModelPanel from './components/ModelPanel'
import Help from './components/Help'
import Intro from './components/Intro'
import Tour from './components/Tour'
import { IconChart, IconSearch, IconShip } from './components/Icons'
import { fmtDate } from './format'

const SPEEDS = [
  { v: 1, label: 'Зараз', short: 'Зараз' },
  { v: 600, label: '10 хв/с', short: '10х' },
  { v: 3600, label: '1 год/с', short: '1г' },
  { v: 14400, label: '4 год/с', short: '4г' },
]

const seenHelp = () => { try { return localStorage.getItem('seaway-help') === '1' } catch { return false } }

export default function App() {
  const [tab, setTab] = useState('vessels')
  const [q, setQ] = useState('')
  const [vessels, setVessels] = useState([])
  const [selected, setSelected] = useState(null)
  const [detail, setDetail] = useState(null)
  const [events, setEvents] = useState(null)
  const [track, setTrack] = useState(null)
  const [remaining, setRemaining] = useState(null)
  const [focusKey, setFocusKey] = useState(null)
  const [help, setHelp] = useState(() => !STATIC && !seenHelp())
  // статичне демо: вступний екран і тур (#tour у посиланні — одразу тур)
  const [intro, setIntro] = useState(STATIC && location.hash !== '#tour')
  const [tour, setTour] = useState(STATIC && location.hash === '#tour')
  const [tourDone, setTourDone] = useState(false)
  const [routes, setRoutes] = useState(null)
  const [ports, setPorts] = useState(null)
  const [queue, setQueue] = useState(null)
  const [live, setLive] = useState({ vessels: [], ais: [], real: [], clock: null, connected: false })
  const [health, setHealth] = useState(null)
  const [mode, setMode] = useState(STATIC ? 'demo' : null) // 'real' | 'demo'
  const [panelOpen, setPanelOpen] = useState(true)

  // статичні дані
  useEffect(() => {
    api.routes().then(setRoutes).catch(() => {})
    api.ports().then(setPorts).catch(() => {})
  }, [])

  // живі позиції через WebSocket
  useEffect(
    () =>
      connectLive((m) =>
        setLive((s) => ({
          vessels: m.vessels,
          ais: m.live ?? s.ais,
          real: m.real ?? s.real,
          clock: m.clock,
          connected: true,
        })),
      ),
    [],
  )

  const speed = live.clock?.speed ?? 1
  // у статичному демо дані не змінюються — оновлення практично вимкнене
  const refreshMs = STATIC ? 3600000 : speed > 1 ? 2500 : 10000

  // список суден (статуси, прогнози)
  const loadVessels = useCallback(() => api.vessels(q.trim()).then(setVessels).catch(() => {}), [q])
  useEffect(() => {
    const t0 = setTimeout(loadVessels, 250) // debounce для пошуку
    const t = setInterval(loadVessels, refreshMs)
    return () => { clearTimeout(t0); clearInterval(t) }
  }, [loadVessels, refreshMs])

  useEffect(() => {
    const load = () => api.health().then(setHealth).catch(() => {})
    load()
    const t = setInterval(load, STATIC ? 3600000 : 30000)
    return () => clearInterval(t)
  }, [])

  useEffect(() => {
    const load = () => api.queue().then(setQueue).catch(() => {})
    load()
    const t = setInterval(load, refreshMs * 3)
    return () => clearInterval(t)
  }, [refreshMs])

  // деталі вибраного судна
  useEffect(() => {
    setDetail(null); setEvents(null); setTrack(null); setRemaining(null)
    if (!selected) { setFocusKey(null); return }
    let alive = true
    let first = true
    const load = () => {
      api.vessel(selected).then((d) => alive && setDetail(d)).catch(() => {})
      api.events(selected).then((d) => alive && setEvents(d)).catch(() => {})
      Promise.all([api.track(selected), api.remaining(selected)]).then(([t, r]) => {
        if (!alive) return
        setTrack(t)
        setRemaining(r)
        if (first) { first = false; setFocusKey(`${selected}-${Date.now()}`) } // показати весь рейс один раз
      }).catch(() => {})
    }
    load()
    const t = setInterval(load, refreshMs)
    return () => { alive = false; clearInterval(t) }
  }, [selected, refreshMs])

  const startTour = () => {
    setSelected(null); setTab('vessels'); setQ(''); setPanelOpen(true); setIntro(false); setTour(true)
  }

  const select = (mmsi) => {
    setSelected(mmsi)
    setTab('vessels')
    setPanelOpen(true)
  }

  // позиції для карти: з WebSocket, а якщо його ще нема — з REST
  const fleet = useMemo(() => {
    const fromRest = (src) => vessels.filter((v) => v.position && v.source === src).map((v) => ({
      mmsi: v.mmsi, name: v.name, lat: v.position.lat, lon: v.position.lon, cog: v.position.cog, sog: v.position.sog,
      real: src === 'aisstream', route_id: v.voyage?.route_id,
    }))
    const demo = live.vessels.length ? live.vessels : fromRest('demo')
    const real = live.real.length ? live.real : fromRest('aisstream')
    return [...demo, ...real]
  }, [live.vessels, live.real, vessels])
  const realCount = vessels.filter((v) => v.source === 'aisstream').length
  const demoCount = vessels.length - realCount
  useEffect(() => {
    if (mode === null && vessels.length) setMode(realCount > 0 ? 'real' : 'demo')
  }, [vessels, mode, realCount])
  const shownVessels = q.trim() ? vessels : vessels.filter((v) => (mode === 'real') === (v.source === 'aisstream'))
  const mapFleet = useMemo(() => fleet.filter((f) => (mode === 'real') === !!f.real), [fleet, mode])

  const statuses = useMemo(() => Object.fromEntries(vessels.map((v) => [v.mmsi, v.status?.code])), [vessels])

  const setSpeed = (v) => api.setSpeed(v).catch(() => {})

  return (
    <div className="app">
      <MapView routes={routes} ports={ports} fleet={mapFleet} statuses={statuses} selected={selected}
        selectedRoute={selected ? (detail?.voyage?.route_id || vessels.find((v) => v.mmsi === selected)?.voyage?.route_id) : null}
        track={track} remaining={remaining} focusKey={focusKey} queue={mode === 'demo' ? queue : null} liveAis={live.ais} onSelect={select} />

      <aside className={`panel ${panelOpen ? 'open' : ''}`}>
        <button className="sheet-handle" onClick={() => setPanelOpen((o) => !o)} aria-label="Згорнути панель" />
        <header className="brand">
          <img src={`${import.meta.env.BASE_URL}logo.svg`} alt="SeaWay" height="34" />
          <div className="brand-right">
            <span className={`live-dot ${live.connected ? 'on' : ''}`}>{STATIC ? 'ДЕМО' : live.connected ? 'LIVE' : 'офлайн'}</span>
            <button className="help-btn" onClick={() => (STATIC ? setIntro(true) : setHelp(true))} title="Як користуватися">?</button>
          </div>
        </header>

        <nav className="tabs">
          <button className={tab === 'vessels' ? 'active' : ''} onClick={() => setTab('vessels')}><IconShip size={16} /> Мої вантажі</button>
          <button className={tab === 'model' ? 'active' : ''} onClick={() => setTab('model')}><IconChart size={16} /> Точність прогнозу</button>
        </nav>

        <div className="panel-body">
          {tab === 'model' ? (
            <ModelPanel />
          ) : selected ? (
            <VesselDetail v={detail} events={events} queue={queue}
              now={detail?.source === 'aisstream' ? Date.now() / 1000 : live.clock?.sim_now ?? Date.now() / 1000}
              onBack={() => setSelected(null)} />
          ) : (
            <>
              <label className="search">
                <IconSearch size={18} />
                <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Назва судна, MMSI або IMO" />
              </label>
              {!q.trim() && !STATIC && (
                <div className="mode" role="tablist">
                  <button className={mode === 'real' ? 'active' : ''} onClick={() => setMode('real')}>
                    Реальні судна <span>{realCount}</span>
                  </button>
                  <button className={mode === 'demo' ? 'active' : ''} onClick={() => setMode('demo')}>
                    Демо <span>{demoCount}</span>
                  </button>
                </div>
              )}
              <VesselList vessels={shownVessels} mode={q.trim() ? 'search' : mode} onSelect={select} ais={health?.aisstream} />
            </>
          )}
        </div>
      </aside>

      {mode === 'demo' && !STATIC && <div className="demo-bar">
        <div className="clock">
          <span className="k">{speed === 1 ? 'Реальний час' : 'Час пришвидшено'}</span>
          <b>{live.clock ? fmtDate(live.clock.sim_now) : '—'}</b>
        </div>
        <div className="speeds" role="group" aria-label="Швидкість демо">
          {SPEEDS.map((s) => (
            <button key={s.v} className={Math.abs(speed - s.v) < 0.5 ? 'active' : ''} onClick={() => setSpeed(s.v)}><span className="full">{s.label}</span><span className="short">{s.short || s.label}</span></button>
          ))}
        </div>
        <button className="reset" onClick={() => api.reset()} title="Повернути демо до поточного моменту">↺</button>
      </div>}

      <div className="legend">
        <span><i style={{ background: '#E8458B' }} />рейс → Шанхай</span>
        <span><i style={{ background: '#1F6FE5' }} />у дорозі</span>
        <span><i style={{ background: '#F79009' }} />на якорі</span>
        <span><i style={{ background: '#0E9384' }} />у порту</span>
        <span><i style={{ background: '#12B76A' }} />прибуло</span>
        <span><em className="ln solid" />пройдено</span>
        <span><em className="ln dash" />попереду</span>
        {mapFleet.some((f) => f.real) && <span><i style={{ background: '#0BA5EC', outline: '2px solid #0A2E73' }} />реальне судно</span>}
        {live.ais.length > 0 && <span><i style={{ background: '#0BA5EC' }} />Балтика live ({live.ais.length})</span>}
      </div>
      {intro && <Intro done={tourDone} onTour={startTour} onFree={() => setIntro(false)} />}
      {tour && <Tour onFinish={() => { setTour(false); setTourDone(true); setIntro(true) }} onExit={() => setTour(false)} />}
      {help && <Help onClose={() => { setHelp(false); try { localStorage.setItem('seaway-help', '1') } catch {} }} />}
    </div>
  )
}
