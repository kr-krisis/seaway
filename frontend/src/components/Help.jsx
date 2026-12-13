// Коротка підказка «як користуватися» — показується при першому відкритті
const STEPS = [
  { n: 1, title: 'Оберіть судно', text: 'Натисніть на картку в списку або на кораблик на карті. Можна знайти судно за назвою.' },
  { n: 2, title: 'Подивіться, коли прибуде', text: 'Велика дата — наш прогноз прибуття в Гданськ. Кольорова позначка показує ризик затримки.' },
  { n: 3, title: 'Слідкуйте за шляхом', text: 'Суцільна лінія — уже пройдено, пунктир — що попереду. Нижче — історія рейсу простими словами.' },
  { n: 4, title: 'Прискорте час (демо)', text: 'Кнопки вгорі справа прокручують час уперед, щоб побачити, як судно рухається.' },
]

export default function Help({ onClose }) {
  return (
    <div className="help-backdrop" onClick={onClose}>
      <div className="help" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Як користуватися">
        <img src={`${import.meta.env.BASE_URL}logo-mark.svg`} alt="" width="44" />
        <h2>Як користуватися SeaWay</h2>
        <ol>
          {STEPS.map((s) => (
            <li key={s.n}><span>{s.n}</span><div><b>{s.title}</b><p>{s.text}</p></div></li>
          ))}
        </ol>
        <button className="primary" onClick={onClose}>Зрозуміло</button>
      </div>
    </div>
  )
}
