const TZ = 'Europe/Kyiv'

export const fmtDate = (ts) =>
  ts == null
    ? '—'
    : new Date(ts * 1000).toLocaleString('uk-UA', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: TZ })

export const fmtDay = (ts) =>
  ts == null ? '—' : new Date(ts * 1000).toLocaleDateString('uk-UA', { day: 'numeric', month: 'long', timeZone: TZ })

export const fmtTime = (ts) =>
  ts == null ? '—' : new Date(ts * 1000).toLocaleTimeString('uk-UA', { hour: '2-digit', minute: '2-digit', timeZone: TZ })

export function fmtDuration(hours) {
  const h = Math.abs(hours)
  if (h < 1) return `${Math.round(h * 60)} хв`
  if (h < 48) return `${Math.round(h)} год`
  const d = Math.floor(h / 24)
  const rest = Math.round(h - d * 24)
  return rest ? `${d} д ${rest} год` : `${d} д`
}

export const fmtKm = (km) => `${Math.round(km).toLocaleString('uk-UA')} км`

export const FLAGS = { LR: '🇱🇷', MH: '🇲🇭', HK: '🇭🇰', PA: '🇵🇦', PT: '🇵🇹', CK: '🇨🇰' }
export const FLAG_NAMES = { LR: 'Ліберія', MH: 'Маршаллові о-ви', HK: 'Гонконг', PA: 'Панама', PT: 'Португалія', CK: 'о-ви Кука' }

export const STATUS_COLORS = {
  loading: 'var(--violet)',
  underway: 'var(--blue)',
  passage: 'var(--sky)',
  anchored: 'var(--amber)',
  in_port: 'var(--teal)',
  delivered: 'var(--green)',
  unknown: 'var(--muted)',
}

export function delayLevel(p) {
  if (p == null) return { label: 'н/д', cls: 'muted' }
  if (p < 0.3) return { label: 'Низький', cls: 'ok' }
  if (p < 0.6) return { label: 'Середній', cls: 'warn' }
  return { label: 'Високий', cls: 'bad' }
}
