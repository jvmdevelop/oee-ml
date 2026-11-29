// Логотип OE²: «O» — кольцо-индикатор OEE (76 %), «E²» — две «E» из OEE
const TAU = Math.PI * 2

// сектор кольца от угла a0 до a1 (радианы, 0 — вверх, по часовой)
function annulus(cx: number, cy: number, R: number, r: number, a0: number, a1: number) {
  const p = (rad: number, a: number) => `${(cx + rad * Math.sin(a)).toFixed(2)} ${(cy - rad * Math.cos(a)).toFixed(2)}`
  const big = a1 - a0 > Math.PI ? 1 : 0
  return `M ${p(R, a0)} A ${R} ${R} 0 ${big} 1 ${p(R, a1)} L ${p(r, a1)} A ${r} ${r} 0 ${big} 0 ${p(r, a0)} Z`
}

interface Props {
  height?: number
  dark?: boolean // на тёмном фоне
}

export function Logo({ height = 26, dark = false }: Props) {
  const ink = dark ? '#FFFFFF' : '#171717'
  const track = dark ? '#3A3A3A' : '#EBEBEB'
  // viewBox: кольцо 100×100, «E» и «²» справа; высота заглавной = 100
  return (
    <svg height={height} viewBox="0 -2 226 102" role="img" aria-label="OE²" style={{ display: 'block' }}>
      <circle cx="50" cy="50" r="40" fill="none" stroke={track} strokeWidth="20" />
      <path d={annulus(50, 50, 50, 30, 0, TAU * 0.76)} fill={ink} />
      <text x="106" y="100" fill={ink} fontFamily="Geist, ui-sans-serif, system-ui, sans-serif" fontWeight="700" fontSize="140">E</text>
      <text x="192" y="38" fill="#D48806" fontFamily="Geist, ui-sans-serif, system-ui, sans-serif" fontWeight="600" fontSize="50">2</text>
    </svg>
  )
}
