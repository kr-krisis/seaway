// Невеликий набір іконок (SVG, stroke = currentColor)
const S = ({ children, size = 18, ...p }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...p}>
    {children}
  </svg>
)

export const IconShip = (p) => (
  <S {...p}><path d="M3 15l2 5h14l2-5-9-3-9 3z" /><path d="M12 12V4" /><path d="M7 13V8h10v5" /></S>
)
export const IconAnchor = (p) => (
  <S {...p}><circle cx="12" cy="5" r="2" /><path d="M12 7v14" /><path d="M5 13a7 7 0 0 0 14 0" /><path d="M8 11h8" /></S>
)
export const IconPort = (p) => (
  <S {...p}><path d="M3 21h18" /><path d="M5 21V10l7-5 7 5v11" /><path d="M9 21v-6h6v6" /></S>
)
export const IconDepart = (p) => (
  <S {...p}><path d="M5 12h14" /><path d="M13 6l6 6-6 6" /></S>
)
export const IconPassage = (p) => (
  <S {...p}><path d="M4 4c3 4 3 12 0 16" /><path d="M20 4c-3 4-3 12 0 16" /><path d="M12 7v10" /><path d="M9.5 14.5 12 17l2.5-2.5" /></S>
)
export const IconSignalOff = (p) => (
  <S {...p}><path d="M2 2l20 20" /><path d="M8.5 16.5a5 5 0 0 1 7 0" /><path d="M5 13a10 10 0 0 1 5.2-2.8" /><path d="M19 13a10 10 0 0 0-2.2-1.6" /><circle cx="12" cy="20" r="1" /></S>
)
export const IconCheck = (p) => (
  <S {...p}><path d="M5 12l5 5 9-10" /></S>
)
export const IconFlag = (p) => (
  <S {...p}><path d="M5 21V4" /><path d="M5 4h11l-2 4 2 4H5" /></S>
)
export const IconClock = (p) => (
  <S {...p}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></S>
)
export const IconSearch = (p) => (
  <S {...p}><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></S>
)
export const IconBack = (p) => (
  <S {...p}><path d="M15 18l-6-6 6-6" /></S>
)
export const IconBox = (p) => (
  <S {...p}><path d="M3 7l9-4 9 4-9 4-9-4z" /><path d="M3 7v10l9 4 9-4V7" /><path d="M12 11v10" /></S>
)
export const IconChart = (p) => (
  <S {...p}><path d="M4 20V10" /><path d="M10 20V4" /><path d="M16 20v-7" /><path d="M22 20H2" /></S>
)
export const IconLoading = (p) => (
  <S {...p}><path d="M4 20h16" /><path d="M6 20V9h5v11" /><path d="M14 20v-6h4v6" /><path d="M8.5 9V4l6 3" /></S>
)

export const EVENT_ICONS = {
  in_port: IconLoading,
  arrived: IconPort,
  departed: IconDepart,
  anchored: IconAnchor,
  anchor_up: IconDepart,
  passage: IconPassage,
  in_passage: IconPassage,
  ais_gap: IconSignalOff,
}
