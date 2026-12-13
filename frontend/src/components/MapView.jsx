import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'

const STYLE = 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json'

const STATUS_HEX = {
  loading: '#7A5AF8',
  underway: '#1F6FE5',
  passage: '#0BA5EC',
  anchored: '#F79009',
  in_port: '#0E9384',
  delivered: '#12B76A',
  unknown: '#98A2B3',
}

// Підписи портів на карті (HTML, щоб не залежати від шрифтів підкладки)
export const REVERSE_COLOR = '#E8458B' // рейси Гданськ → Шанхай

const PORT_LABELS = {
  CNSHA: { role: 'major', title: 'Шанхай' },
  PLGDN: { role: 'major', title: 'Гданськ' },
  SGSIN: { role: 'stop', title: 'Сінгапур' },
  NLRTM: { role: 'stop', title: 'Роттердам' },
  SUEZ: { role: 'stop', title: 'Суецький канал' },
}

// Іконка судна: загострений корпус, ніс угору (обертається за курсом)
function shipImage(color, size = 44, outline = '#fff') {
  const c = document.createElement('canvas')
  c.width = c.height = size
  const g = c.getContext('2d')
  const s = size / 44
  g.scale(s, s)
  g.translate(22, 22)
  g.beginPath()
  g.moveTo(0, -17)
  g.bezierCurveTo(7, -9, 8, 0, 7.5, 14)
  g.lineTo(-7.5, 14)
  g.bezierCurveTo(-8, 0, -7, -9, 0, -17)
  g.closePath()
  g.shadowColor = 'rgba(10,46,115,.35)'
  g.shadowBlur = 4
  g.fillStyle = color
  g.fill()
  g.shadowBlur = 0
  g.lineWidth = 2.4
  g.strokeStyle = outline
  g.stroke()
  g.beginPath()
  g.arc(0, 2, 2.6, 0, Math.PI * 2)
  g.fillStyle = '#fff'
  g.fill()
  return g.getImageData(0, 0, size, size)
}

function portMarker({ role, title, sub }) {
  const el = document.createElement('div')
  el.className = `pin pin-${role}`
  if (role === 'stop') {
    el.innerHTML = `<span class="pin-dot"></span><span class="pin-text">${title}</span>`
  } else {
    const badge = role === 'start' ? '●' : role === 'finish' ? '⚑' : '⚓'
    el.innerHTML = `<span class="pin-badge">${badge}</span>
      <span class="pin-card">${sub ? `<small>${sub}</small>` : ''}<b>${title}</b></span>`
  }
  return el
}

const fc = (features) => ({ type: 'FeatureCollection', features })
const line = (coords) => fc(coords && coords.length > 1 ? [{ type: 'Feature', geometry: { type: 'LineString', coordinates: coords }, properties: {} }] : [])

export default function MapView({ routes, ports, fleet, statuses, selected, selectedRoute, track, remaining, focusKey, queue, liveAis, onSelect }) {
  const el = useRef(null)
  const map = useRef(null)
  const ready = useRef(false)
  const nameTag = useRef(null)
  const onSelectRef = useRef(onSelect)
  onSelectRef.current = onSelect

  const pad = () =>
    window.innerWidth > 820
      ? { left: 440, right: 60, top: 100, bottom: 70 }
      : { left: 30, right: 30, top: 80, bottom: window.innerHeight * 0.58 }

  // ініціалізація карти
  useEffect(() => {
    const m = new maplibregl.Map({
      container: el.current,
      style: STYLE,
      center: [62, 28],
      zoom: 2.15,
      attributionControl: { compact: true },
      // на телефонах із щільністю 3x малюємо в 2x: різниці майже не видно, а навантаження в ~2 рази менше
      pixelRatio: Math.min(window.devicePixelRatio || 1, 2),
      fadeDuration: 0,
      maxTileCacheSize: 200,
    })
    map.current = m
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'bottom-right')
    const hover = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 16, className: 'ship-tip' })

    m.on('load', () => {
      Object.entries(STATUS_HEX).forEach(([k, col]) => m.addImage(`ship-${k}`, shipImage(col), { pixelRatio: 2 }))
      m.addImage('ship-real', shipImage('#0BA5EC', 44, '#0A2E73'), { pixelRatio: 2 })
      m.addImage('ship-rev', shipImage(REVERSE_COLOR), { pixelRatio: 2 })
      m.addImage('ship-real-rev', shipImage(REVERSE_COLOR, 44, '#0A2E73'), { pixelRatio: 2 })

      for (const id of ['routes', 'track', 'remaining', 'queue', 'live', 'fleet']) m.addSource(id, { type: 'geojson', data: fc([]) })

      // загальний маршрут — ледь помітний пунктир
      m.addLayer({ id: 'routes', type: 'line', source: 'routes',
        paint: { 'line-color': '#5B8FD9', 'line-width': 1.5, 'line-opacity': 0.5, 'line-dasharray': [2, 3] } })
      // що судну ще лишилось пройти
      m.addLayer({ id: 'remaining', type: 'line', source: 'remaining',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#2F86F6', 'line-width': 3, 'line-dasharray': [1.5, 1.5] } })
      // вже пройдений шлях
      m.addLayer({ id: 'track-casing', type: 'line', source: 'track',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#fff', 'line-width': 7, 'line-opacity': 0.9 } })
      m.addLayer({ id: 'track', type: 'line', source: 'track',
        layout: { 'line-cap': 'round', 'line-join': 'round' },
        paint: { 'line-color': '#0A2E73', 'line-width': 3.5 } })
      m.addLayer({ id: 'queue', type: 'circle', source: 'queue', minzoom: 6,
        paint: { 'circle-radius': 4, 'circle-color': '#98A2B3', 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.5 } })
      m.addLayer({ id: 'live', type: 'circle', source: 'live',
        paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 1.5, 9, 4],
          'circle-color': '#0BA5EC', 'circle-opacity': 0.7 } })
      m.addLayer({ id: 'fleet-halo', type: 'circle', source: 'fleet', filter: ['==', ['get', 'selected'], true],
        paint: { 'circle-radius': 22, 'circle-color': '#2F86F6', 'circle-opacity': 0.18,
          'circle-stroke-color': '#2F86F6', 'circle-stroke-width': 1.5, 'circle-stroke-opacity': 0.6 } })
      m.addLayer({ id: 'fleet', type: 'symbol', source: 'fleet',
        layout: {
          'icon-image': ['case',
            ['all', ['get', 'real'], ['==', ['get', 'route_id'], 'GDN-SHA']], 'ship-real-rev',
            ['get', 'real'], 'ship-real',
            ['==', ['get', 'route_id'], 'GDN-SHA'], 'ship-rev',
            ['concat', 'ship-', ['get', 'status']]],
          'icon-size': ['case', ['get', 'selected'], 1.45, 1.15],
          'icon-rotate': ['get', 'cog'],
          'icon-rotation-alignment': 'map',
          'icon-allow-overlap': true,
          'icon-ignore-placement': true,
        } })

      m.on('click', 'fleet', (e) => onSelectRef.current(e.features[0].properties.mmsi))
      m.on('mousemove', 'fleet', (e) => {
        m.getCanvas().style.cursor = 'pointer'
        const p = e.features[0].properties
        const dir = p.route_id === 'GDN-SHA' ? `<span style="color:${REVERSE_COLOR}">→ Шанхай</span>` : '<span style="color:#1F6FE5">→ Гданськ</span>'
        hover.setLngLat(e.features[0].geometry.coordinates).setHTML(`<b>${p.name}</b> ${dir}${p.real ? ' · реальне' : ''}<br/><small>натисніть, щоб відкрити</small>`).addTo(m)
      })
      m.on('mouseleave', 'fleet', () => { m.getCanvas().style.cursor = ''; hover.remove() })
      m.on('click', 'live', (e) => {
        const p = e.features[0].properties
        new maplibregl.Popup({ closeButton: false })
          .setLngLat(e.lngLat)
          .setHTML(`<b>${p.name || 'Без назви'}</b><br/>MMSI ${p.mmsi}<br/>${(+p.sog || 0).toFixed(1)} вуз.<br/><small>живі дані AISStream</small>`)
          .addTo(m)
      })

      m.fitBounds([[-10, -2], [124, 58]], { padding: pad(), duration: 0 })
      ready.current = true
      m.fire('seaway:ready')
    })
    return () => m.remove()
  }, [])

  const whenReady = (fn) => {
    const m = map.current
    if (ready.current) fn(m)
    else m?.once('seaway:ready', () => fn(m))
  }
  const lastData = useRef({})
  const setData = (id, data) => {
    const key = JSON.stringify(data)
    if (lastData.current[id] === key) return // нічого не змінилось — не перемальовуємо
    lastData.current[id] = key
    whenReady((m) => m.getSource(id)?.setData(data))
  }

  useEffect(() => {
    if (routes) setData('routes', fc(routes.map((r) => ({ type: 'Feature', geometry: r.geometry, properties: { id: r.id } }))))
  }, [routes])

  // мітки портів; для вибраного судна — «Звідки» і «Куди» за напрямком рейсу
  useEffect(() => {
    if (!ports) return
    const markers = []
    const [from, to] = selectedRoute === 'GDN-SHA' ? ['PLGDN', 'CNSHA'] : selectedRoute ? ['CNSHA', 'PLGDN'] : []
    whenReady((m) => {
      ports.forEach((p) => {
        let cfg = PORT_LABELS[p.id]
        if (!cfg) return
        if (p.id === from) cfg = { ...cfg, role: 'start', sub: 'Звідки' }
        if (p.id === to) cfg = { ...cfg, role: 'finish', sub: 'Куди' }
        const anchor = cfg.role === 'stop' ? 'left' : 'bottom'
        markers.push(new maplibregl.Marker({ element: portMarker(cfg), anchor, offset: cfg.role === 'stop' ? [-5, 0] : [0, 4] })
          .setLngLat([p.lon, p.lat]).addTo(m))
      })
    })
    return () => markers.forEach((mk) => mk.remove())
  }, [ports, selectedRoute])

  useEffect(() => {
    setData('fleet', fc(fleet.map((v) => ({
      type: 'Feature', geometry: { type: 'Point', coordinates: [v.lon, v.lat] },
      properties: { mmsi: v.mmsi, name: v.name, cog: v.cog || 0, status: statuses[v.mmsi] || 'underway', selected: v.mmsi === selected,
        real: !!v.real, route_id: v.route_id || 'SHA-GDN' },
    }))))
    // підпис з назвою вибраного судна
    const v = fleet.find((x) => x.mmsi === selected)
    whenReady((m) => {
      if (!v) { nameTag.current?.remove(); nameTag.current = null; return }
      if (!nameTag.current) {
        const tag = document.createElement('div')
        tag.className = 'ship-name'
        nameTag.current = new maplibregl.Marker({ element: tag, anchor: 'top', offset: [0, 18] }).setLngLat([v.lon, v.lat]).addTo(m)
      }
      nameTag.current.getElement().textContent = v.name
      nameTag.current.setLngLat([v.lon, v.lat])
    })
  }, [fleet, statuses, selected])

  useEffect(() => setData('track', track || fc([])), [track])
  useEffect(() => setData('remaining', line(remaining?.geometry?.coordinates)), [remaining])
  // загальний маршрут ховаємо, коли вибрано судно — щоб було видно саме його шлях
  useEffect(() => whenReady((m) => m.setPaintProperty('routes', 'line-opacity', selected ? 0.15 : 0.5)), [selected])

  useEffect(() => {
    if (queue)
      setData('queue', fc(queue.background.map((q) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [q.lon, q.lat] }, properties: {} }))))
  }, [queue])

  useEffect(() => {
    setData('live', fc((liveAis || []).map((v) => ({
      type: 'Feature', geometry: { type: 'Point', coordinates: [v.lon, v.lat] },
      properties: { mmsi: v.mmsi, name: v.name, sog: v.sog } }))))
  }, [liveAis])

  // при виборі судна показати весь його рейс: від Шанхая до Гданська
  useEffect(() => {
    if (!focusKey) {
      whenReady((m) => m.fitBounds([[-10, -2], [124, 58]], { padding: pad(), duration: 900 }))
      return
    }
    const coords = [...(track?.geometry?.coordinates || []), ...(remaining?.geometry?.coordinates || [])]
    if (coords.length < 2) return
    const b = coords.reduce((bb, c) => bb.extend(c), new maplibregl.LngLatBounds(coords[0], coords[0]))
    whenReady((m) => m.fitBounds(b, { padding: pad(), duration: 900, maxZoom: 7 }))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusKey])

  return <div ref={el} className="map" />
}
