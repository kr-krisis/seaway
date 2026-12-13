import { useEffect, useLayoutEffect, useRef, useState } from 'react'

// Покроковий тур: синя рамка навколо елемента + картка-підказка.
// step.target — CSS-селектор; step.click — перейти далі після кліку по елементу,
// інакше — кнопка «Далі». step.before — що зробити перед кроком (напр. відкрити вкладку).
export const STEPS = [
  {
    target: '[data-mmsi="636021944"]',
    click: true,
    title: 'Оберіть вантаж',
    text: 'Це список суден із контейнерами. Натисніть на BALTIC STAR — воно зараз в Індійському океані.',
  },
  {
    target: '.arrival',
    title: 'Коли прибуде',
    text: 'Головне — дата прибуття в Гданськ. Кольорова позначка показує, чи ймовірна затримка.',
  },
  {
    target: '.why summary',
    click: true,
    title: 'Чому така дата?',
    text: 'Натисніть, щоб побачити пояснення: чим наш прогноз відрізняється від дати, яку вказав капітан.',
  },
  {
    target: '.route',
    title: 'Скільки пройдено',
    text: 'Шкала від порту відправлення до порту призначення. На карті суцільна лінія — пройдений шлях, пунктир — що попереду.',
  },
  {
    target: '.timeline',
    title: 'Історія рейсу',
    text: 'Усі події простими словами, як у службі доставки: порти, черги, канали. Вгорі — що буде далі.',
  },
  {
    target: '.tabs button:nth-child(2)',
    click: true,
    title: 'Чи можна довіряти?',
    text: 'Відкрийте вкладку «Точність прогнозу».',
  },
  {
    target: '.trust',
    title: '98 зі 100',
    text: 'Стільки прогнозів збуваються з точністю до доби. Нижче — порівняння з датою від капітана.',
    last: true,
  },
]

function useRect(selector, deps) {
  const [rect, setRect] = useState(null)
  useLayoutEffect(() => {
    let raf = 0
    const measure = () => {
      raf = 0
      const el = document.querySelector(selector)
      if (el) {
        const r = el.getBoundingClientRect()
        const n = { x: Math.round(r.x), y: Math.round(r.y), width: Math.round(r.width), height: Math.round(r.height) }
        setRect((p) => (p && p.x === n.x && p.y === n.y && p.width === n.width && p.height === n.height ? p : n))
      } else setRect(null)
    }
    const schedule = () => { if (!raf) raf = requestAnimationFrame(measure) }
    measure()
    const t = setInterval(schedule, 250) // елемент може з'явитися пізніше (після завантаження)
    window.addEventListener('scroll', schedule, true)
    window.addEventListener('resize', schedule)
    return () => {
      clearInterval(t)
      cancelAnimationFrame(raf)
      window.removeEventListener('scroll', schedule, true)
      window.removeEventListener('resize', schedule)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return rect
}

export default function Tour({ onFinish, onExit }) {
  const [i, setI] = useState(0)
  const step = STEPS[i]
  const rect = useRect(step.target, [i])
  const tip = useRef(null)
  const [shake, setShake] = useState(false)

  // прокрутити до елемента
  useEffect(() => {
    const t = setTimeout(() => document.querySelector(step.target)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }), 150)
    return () => clearTimeout(t)
  }, [i, step.target])

  const next = () => (step.last ? onFinish() : setI((x) => x + 1))

  // крок із кліком: слухаємо клік по цільовому елементу
  useEffect(() => {
    if (!step.click) return
    const h = (e) => {
      const el = document.querySelector(step.target)
      if (el && el.contains(e.target)) setTimeout(next, 250)
      else if (!e.target.closest('.tour-tip')) { setShake(true); setTimeout(() => setShake(false), 400) }
    }
    document.addEventListener('click', h, true)
    return () => document.removeEventListener('click', h, true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [i])

  const W = window.innerWidth, H = window.innerHeight
  const tw = Math.min(320, W - 24)
  let style = { width: tw, left: (W - tw) / 2, top: H / 2 - 80 }
  if (rect) {
    const th = tip.current?.offsetHeight || 160
    const below = rect.y + rect.height + 14 + th < H
    const top = below ? rect.y + rect.height + 14 : Math.max(12, rect.y - th - 14)
    const left = Math.max(12, Math.min(W - tw - 12, rect.x + rect.width / 2 - tw / 2))
    style = { width: tw, left, top: Math.min(top, H - th - 12) }
  }

  return (
    <>
      {rect && (
        <div className="tour-ring" style={{ left: rect.x - 5, top: rect.y - 5, width: rect.width + 10, height: rect.height + 10 }} />
      )}
      <div ref={tip} className={`tour-tip ${shake ? 'shake' : ''}`} style={style} role="dialog" aria-live="polite">
        <div className="tt-k"><b>Крок {i + 1} з {STEPS.length}</b> · де мій вантаж</div>
        <div className="tt-bar"><span style={{ width: `${((i + 1) / STEPS.length) * 100}%` }} /></div>
        <h3>{step.title}</h3>
        <p>{step.text}</p>
        <div className="tt-row">
          <button onClick={() => i > 0 && setI(i - 1)} style={{ visibility: i ? 'visible' : 'hidden' }}>← Назад</button>
          <span style={{ flex: 1 }} />
          <button onClick={onExit}>Вийти</button>
          {!step.click && <button className="nx" onClick={next}>{step.last ? 'Готово' : 'Далі'}</button>}
        </div>
      </div>
    </>
  )
}
