const j = async (r) => {
  if (!r.ok) throw new Error(`${r.status}`)
  return r.json()
}

// ---------------------------------------------------------------- статичне демо
// VITE_STATIC=1: сайт працює без бекенду, на знімку даних з public/data/*.json
export const STATIC = import.meta.env.VITE_STATIC === '1'
const BASE = import.meta.env.BASE_URL || '/'
const TS_KEY = /(^ts$|_ts$|^sim_now$|^real_now$)/
let offsetP = null
// зсуваємо всі часові мітки знімка так, ніби дані зняті щойно
const offset = () =>
  (offsetP ??= fetch(`${BASE}data/clock.json`).then(j).then((c) => Date.now() / 1000 - c.snapshot_ts))
function shift(o, d) {
  if (Array.isArray(o)) return o.map((x) => shift(x, d))
  if (o && typeof o === 'object') {
    const r = {}
    for (const [k, v] of Object.entries(o)) r[k] = typeof v === 'number' && TS_KEY.test(k) ? v + d : shift(v, d)
    return r
  }
  return o
}
const cache = new Map()
const sj = (name) => {
  if (!cache.has(name)) cache.set(name, offset().then((d) => fetch(`${BASE}data/${name}.json`).then(j).then((x) => shift(x, d))))
  return cache.get(name)
}

const staticApi = {
  vessels: (q) => sj('vessels').then((vs) => {
    const s = (q || '').toLowerCase()
    return s ? vs.filter((v) => v.name.toLowerCase().includes(s) || String(v.mmsi).startsWith(s) || String(v.imo).startsWith(s)) : vs
  }),
  vessel: (id) => sj(`vessel_${id}`),
  events: (id) => sj(`events_${id}`),
  track: (id) => sj(`track_${id}`),
  remaining: (id) => sj(`remaining_${id}`),
  routes: () => sj('routes'),
  ports: () => sj('ports'),
  queue: () => sj('queue'),
  metrics: () => sj('metrics'),
  health: () => Promise.resolve({ aisstream: { connected: false }, database: 'static' }),
  setSpeed: () => Promise.resolve(),
  reset: () => Promise.resolve(),
}

const liveApi = {
  vessels: (q) => fetch(`/api/vessels${q ? `?q=${encodeURIComponent(q)}` : ''}`).then(j),
  vessel: (id) => fetch(`/api/vessels/${id}`).then(j),
  events: (id) => fetch(`/api/vessels/${id}/events`).then(j),
  track: (id) => fetch(`/api/vessels/${id}/track`).then(j),
  remaining: (id) => fetch(`/api/vessels/${id}/remaining`).then(j),
  routes: () => fetch('/api/routes').then(j),
  ports: () => fetch('/api/ports').then(j),
  queue: () => fetch('/api/queue/gdansk').then(j),
  metrics: () => fetch('/api/model/metrics').then(j),
  health: () => fetch('/api/health').then(j),
  setSpeed: (speed) =>
    fetch('/api/demo/speed', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ speed }),
    }).then(j),
  reset: () => fetch('/api/demo/reset', { method: 'POST' }).then(j),
}

export const api = STATIC ? staticApi : liveApi

export function connectLive(onMessage) {
  if (STATIC) {
    // без WebSocket: позиції суден зі знімка, годинник — реальний
    let alive = true
    const tick = () =>
      staticApi.vessels().then((vs) => {
        if (!alive) return
        onMessage({
          vessels: vs.filter((v) => v.position).map((v) => ({
            mmsi: v.mmsi, name: v.name, lat: v.position.lat, lon: v.position.lon, cog: v.position.cog,
            sog: v.position.sog, route_id: v.voyage?.route_id,
          })),
          clock: { sim_now: Date.now() / 1000, speed: 1 },
          live: [],
          real: [],
        })
      })
    tick() // знімок статичний — достатньо одного разу
    return () => { alive = false }
  }
  let ws
  let closed = false
  const open = () => {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    ws = new WebSocket(`${proto}://${location.host}/ws/live`)
    ws.onmessage = (e) => onMessage(JSON.parse(e.data))
    ws.onclose = () => {
      if (!closed) setTimeout(open, 2000) // автоперепідключення
    }
  }
  open()
  return () => {
    closed = true
    ws && ws.close()
  }
}
