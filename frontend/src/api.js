const j = async (r) => {
  if (!r.ok) throw new Error(`${r.status}`)
  return r.json()
}

export const api = {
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

export function connectLive(onMessage) {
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
