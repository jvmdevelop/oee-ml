import { Progress, Tooltip } from 'antd'
import { type ShiftView, num, pct } from '../api'

function Kpi({ title, value, sub, accent }: { title: string; value: string; sub?: string; accent?: string }) {
  return (
    <div className="box">
      <div className="box-title">{title}</div>
      <div className="kpi-value num" style={{ color: accent }}>{value}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </div>
  )
}

export function Kpis({ v }: { v: ShiftView }) {
  const o = v.output
  const parts = [
    { label: 'Доступность', value: v.oee.availability, hint: `работа ${num(v.times.run_min)} из ${num(v.times.planned_min * v.times.coverage)} мин` },
    { label: 'Производительность', value: v.oee.performance, hint: 'идеальное время / фактическая работа' },
    { label: 'Качество', value: v.oee.quality, hint: `годные ${num(o.good)} из ${num(o.total)}` },
  ]
  return (
    <>
      <div className="grid-kpi">
        <Kpi title="План годных" value={num(o.target_good)} sub="сменное задание" />
        <Kpi title="Факт годных" value={num(o.good)} sub={`выпущено ${num(o.total)}`} />
        <Kpi title="Недовыпуск" value={num(o.shortfall)} accent={o.shortfall ? '#cf1322' : '#389e0d'} sub={o.shortfall ? 'до плана' : 'план выполнен'} />
        <Kpi title="Брак" value={num(o.rejected)} sub={`из ${num(o.total)} по ОТК`} />
      </div>
      <div className="grid-oee">
        <div className="box" style={{ display: 'flex', alignItems: 'center', gap: 20 }}>
          <Progress type="circle" percent={+(v.oee.oee * 100).toFixed(1)} size={92} strokeColor="#171717" trailColor="#f5f5f5"
            strokeWidth={8} format={() => <span className="num" style={{ fontSize: 22, fontWeight: 600 }}>{pct(v.oee.oee, 0)}</span>} />
          <div>
            <div style={{ fontWeight: 600, fontSize: 17 }}>OEE</div>
            <div className="kpi-sub">доступность × производительность × качество</div>
          </div>
        </div>
        {parts.map((p) => (
          <Tooltip key={p.label} title={p.hint}>
            <div className="box">
              <div className="box-title">{p.label}</div>
              <div className="kpi-value num">{pct(p.value, 2)}</div>
              <div className="meter"><div style={{ width: `${Math.min(p.value, 1) * 100}%` }} /></div>
            </div>
          </Tooltip>
        ))}
      </div>
    </>
  )
}
