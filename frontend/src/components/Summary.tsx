import { Progress, Tooltip } from 'antd'
import { CATEGORY_COLOR, type ShiftView, num, pct } from '../api'

// Левая колонка: итоги смены — всегда на виду, пока мастер разбирает остановки
export function Summary({ v, onStops }: { v: ShiftView; onStops: () => void }) {
  const o = v.output
  const max = o.theoretical_max || 1
  const losses = [
    { label: 'годные', value: o.good, color: '#389e0d' },
    { label: 'остановки', value: v.losses.availability, color: '#cf1322' },
    { label: 'медленные циклы', value: v.losses.performance, color: '#d48806' },
    { label: 'брак', value: v.losses.quality, color: '#722ed1' },
  ]
  const parts = [
    { label: 'Доступность', value: v.oee.availability, hint: 'доля времени, когда станок работал' },
    { label: 'Скорость', value: v.oee.performance, hint: 'насколько циклы близки к идеальному' },
    { label: 'Качество', value: v.oee.quality, hint: 'доля годных изделий' },
  ]
  const totalMin = Object.values(v.minutes_by_category).reduce((a, b) => a + b, 0)

  return (
    <aside className="side">
      <div className="side-block">
        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          <Progress type="circle" percent={+(v.oee.oee * 100).toFixed(1)} size={72} strokeColor="#171717" trailColor="#f0f0f0"
            strokeWidth={10} format={() => <span className="num" style={{ fontSize: 17, fontWeight: 600 }}>{pct(v.oee.oee, 0)}</span>} />
          <div>
            <div style={{ fontWeight: 600 }}>Эффективность станка</div>
            <div className="kpi-sub">OEE за смену</div>
          </div>
        </div>
        {parts.map((p) => (
          <Tooltip key={p.label} title={p.hint} placement="right">
            <div className="mini-row">
              <span>{p.label}</span>
              <div className="mini-track"><div style={{ width: `${Math.min(p.value, 1) * 100}%` }} /></div>
              <b className="num">{pct(p.value, 0)}</b>
            </div>
          </Tooltip>
        ))}
      </div>

      <div className="side-block">
        <div className="stat-row"><span>План</span><b className="num">{num(o.target_good)}</b></div>
        <div className="stat-row"><span>Сделано годных</span><b className="num">{num(o.good)}</b></div>
        <div className="stat-row"><span>Не хватило</span>
          <b className="num" style={{ color: o.shortfall ? '#cf1322' : '#389e0d' }}>{o.shortfall ? num(o.shortfall) : 'план выполнен'}</b></div>
        <div className="stat-row"><span>Брак</span><b className="num">{num(o.rejected)}</b></div>
      </div>

      <div className="side-block">
        <div className="side-title">Куда делись изделия <span className="kpi-sub">из {num(max)}</span></div>
        <div className="bar bar-sm">
          {losses.map((p) => (
            <div key={p.label} title={`${p.label}: ${num(p.value)}`} onClick={p.label === 'остановки' ? onStops : undefined}
              style={{ flex: `${Math.max(p.value, 0) / max} 0 0`, background: p.color, cursor: p.label === 'остановки' ? 'pointer' : 'default' }} />
          ))}
        </div>
        {losses.map((p) => (
          <div key={p.label} className="stat-row sm">
            <span><i className="sq" style={{ background: p.color }} />{p.label}</span>
            <b className="num">{p.label === 'годные' ? num(p.value) : `−${num(p.value)}`}</b>
          </div>
        ))}
      </div>

      <div className="side-block">
        <div className="side-title">Простой по причинам <span className="kpi-sub">{num(totalMin)} мин</span></div>
        {Object.entries(v.minutes_by_category).map(([cat, min]) => (
          <div key={cat} className="cat-row">
            <span>{cat}</span>
            <div className="cat-track"><div style={{ width: `${totalMin ? (min / totalMin) * 100 : 0}%`, background: CATEGORY_COLOR[cat] }} /></div>
            <b className="num" style={{ textAlign: 'right' }}>{num(min)} м</b>
          </div>
        ))}
      </div>
    </aside>
  )
}
