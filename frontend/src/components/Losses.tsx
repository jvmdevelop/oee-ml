import { Card, Typography } from 'antd'
import { type ShiftView, num } from '../api'

// «Куда делись изделия»: от теоретического максимума к факту
export function Losses({ v }: { v: ShiftView }) {
  const max = v.output.theoretical_max
  const steps = [
    { label: 'Остановки', value: v.losses.availability, color: '#cf1322' },
    { label: 'Медленные циклы', value: v.losses.performance, color: '#d48806' },
    { label: 'Брак', value: v.losses.quality, color: '#722ed1' },
  ]
  const w = (x: number) => `${Math.max((x / max) * 100, 0.5)}%`
  return (
    <Card size="small" title="Почему не теоретический максимум — потери в изделиях">
      <div style={{ display: 'flex', height: 34, borderRadius: 6, overflow: 'hidden', background: '#f5f5f5' }}>
        <div style={{ width: w(v.output.good), background: '#389e0d', color: '#fff', padding: '6px 8px', whiteSpace: 'nowrap' }}>
          годные {num(v.output.good)}
        </div>
        {steps.map((s) => (
            <div key={s.label} title={`${s.label}: −${num(s.value)}`}
              style={{ width: w(s.value), background: s.color, color: '#fff', padding: '6px 4px', overflow: 'hidden', whiteSpace: 'nowrap' }}>
              −{num(s.value)}
            </div>
        ))}
      </div>
      <Typography.Paragraph type="secondary" style={{ margin: '8px 0 0' }}>
        Максимум за плановое время {num(max)} шт. → остановки −{num(steps[0].value)}, медленные циклы −{num(steps[1].value)},
        брак −{num(steps[2].value)} = <b>{num(v.output.good)} годных</b>. Минута простоя ≈ {num(max / v.times.planned_min)} изделия.
      </Typography.Paragraph>
    </Card>
  )
}
