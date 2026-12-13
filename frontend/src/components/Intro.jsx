import { useEffect, useState } from 'react'
import QRCode from 'qrcode'

// Вступний екран інтерактивного демо (для показу за QR-кодом із презентації)
export default function Intro({ onTour, onFree, done }) {
  const [qr, setQr] = useState(null)
  const url = location.href.split('#')[0]
  useEffect(() => {
    QRCode.toDataURL(url, { margin: 1, width: 360, color: { dark: '#0A2E73', light: '#ffffff' } }).then(setQr).catch(() => {})
  }, [url])

  return (
    <div className="intro">
      <div className="intro-wrap">
        <div className="intro-main">
          <img src="logo-white.svg" alt="SeaWay" height="40" />
          {done ? (
            <>
              <h1>Тур пройдено <em>✓</em></h1>
              <p className="lead">Ви знайшли вантаж, побачили дату прибуття, історію рейсу і наскільки точний прогноз.
                Тепер клацайте самі: рожеві кораблики пливуть у Шанхай, решта — у Гданськ.</p>
            </>
          ) : (
            <>
              <h1>Де мій вантаж? <em>Подивіться, як відстежимо.</em></h1>
              <p className="lead">Інтерактивне демо SeaWay: відстеження морських вантажів Шанхай ⇄ Гданськ
                і прогноз часу прибуття на основі AIS-даних та машинного навчання.</p>
              <ul className="how">
                <li><span>🚢</span>Натискайте на судна в списку чи на карті.</li>
                <li><span>🎯</span>Синя рамка й підказка покажуть, куди натиснути далі.</li>
                <li><span>📊</span>Вкладка «Точність прогнозу» — наскільки можна довіряти даті.</li>
              </ul>
            </>
          )}
          <div className="cta">
            <button className="btn b1" onClick={onTour}>
              <span>{done ? 'Пройти тур ще раз' : 'Тур: відстежити вантаж'}<br /><small>7 кроків із підказками</small></span><span>→</span>
            </button>
            <button className="btn b3" onClick={onFree}>
              <span>Вільний перегляд<br /><small>Клацайте самі, без підказок</small></span><span>→</span>
            </button>
          </div>
        </div>
        {qr && (
          <aside className="intro-qr">
            <img src={qr} alt="QR-код на це демо" />
            <b>Відкрийте на телефоні</b>
            <span>Наведіть камеру на QR-код</span>
            <a href={qr} download="seaway-demo-qr.png">Завантажити QR</a>
          </aside>
        )}
      </div>
    </div>
  )
}
