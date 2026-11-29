import { type ShiftView, num } from '../api'

// «Куда делись изделия»: от теоретического максимума к факту
export function Losses({ v, onStops }: { v: ShiftView; onStops?: () => void }) {
  const max = v.output.theoretical_max || 1
  const parts = [
    { label: 'годные', value: v.output.good, color: '#389e0d' },
    { label: 'остановки', value: v.losses.availability, color: '#cf1322' },
    { label: 'медленные циклы', value: v.losses.performance, color: '#d48806' },
    { label: 'брак', value: v.losses.quality, color: '#722ed1' },
  ]
  return (
    <div className="box">
      <div className="bar">
        {parts.map((p, i) => (
          <div key={p.label} title={p.label === 'остановки' ? 'К разбору остановок' : `${p.label}: ${num(p.value)}`}
            onClick={p.label === 'остановки' ? onStops : undefined}
            style={{ flex: `${Math.max(p.value, 0) / max} 0 0`, background: p.color, cursor: p.label === 'остановки' ? 'pointer' : 'default' }}>
            <span className="num">{i === 0 ? num(p.value) : `−${num(p.value)}`}</span>
          </div>
        ))}
      </div>
      <div className="legend">
        {parts.map((p) => <span key={p.label}><i style={{ background: p.color }} />{p.label} {num(p.value)}</span>)}
        <span style={{ marginLeft: 'auto' }}>максимум {num(v.output.theoretical_max)} шт · минута простоя ≈ {num(max / (v.times.planned_min || 1))} изд.</span>
      </div>
    </div>
  )
}
