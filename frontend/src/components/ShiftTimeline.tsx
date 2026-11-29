import { Tooltip } from 'antd'
import { CATEGORY_COLOR, type ShiftView, hhmm } from '../api'

const STATE_COLOR: Record<string, string> = {
  RUN: '#52c41a',
  BREAK: '#d4d4d4',
  NO_SIGNAL: 'repeating-linear-gradient(45deg, #a3a3a3 0 4px, #fff 4px 8px)',
}
const STATE_LABEL: Record<string, string> = { RUN: 'работа', STOP: 'остановка', BREAK: 'перерыв', NO_SIGNAL: 'нет связи' }

export function ShiftTimeline({ v, selected, onSelect }: { v: ShiftView; selected?: string; onSelect: (id: string) => void }) {
  const t0 = Date.parse(v.summary.start)
  const span = Date.parse(v.summary.end) - t0
  const x = (iso: string) => ((Date.parse(iso) - t0) / span) * 100
  const stopCat = Object.fromEntries(v.stops.map((s) => [s.record_id, s.category]))
  const startHour = Number(v.summary.start.slice(11, 13)) // локальное время завода
  const hours = Array.from({ length: Math.round(span / 3.6e6) + 1 }, (_, i) => i)

  return (
    <div className="box">
      <div className="track">
        {v.states.map((s) => {
          const isStop = s.state === 'STOP'
          return (
            <Tooltip key={s.record_id} title={`${STATE_LABEL[s.state] ?? s.state} ${hhmm(s.start)}–${hhmm(s.end)}${isStop ? ` · ${stopCat[s.record_id]}` : ''}`}>
              <div
                onClick={() => isStop && onSelect(s.record_id)}
                style={{
                  left: `${x(s.start)}%`, width: `${x(s.end) - x(s.start)}%`,
                  top: isStop ? 4 : 14, bottom: isStop ? 4 : 14,
                  background: isStop ? CATEGORY_COLOR[stopCat[s.record_id]] ?? '#cf1322' : STATE_COLOR[s.state] ?? '#999',
                  borderRadius: isStop ? 6 : 0,
                  cursor: isStop ? 'pointer' : 'default',
                  boxShadow: selected === s.record_id ? '0 0 0 2px #fff, 0 0 0 4px #171717' : undefined,
                  zIndex: isStop ? 2 : 1,
                }}
              />
            </Tooltip>
          )
        })}
      </div>
      <div className="ticks">
        {hours.map((h) => (
          <span key={h} className="num" style={{ position: 'absolute', left: `${(h * 3.6e6 / span) * 100}%`, transform: `translateX(${h === 0 ? '0' : h === hours.length - 1 ? '-100%' : '-50%'})` }}>
            {String((startHour + h) % 24).padStart(2, '0')}:00
          </span>
        ))}
      </div>
      <div className="legend">
        <span><i style={{ background: STATE_COLOR.RUN }} />работа</span>
        <span><i style={{ background: '#cf1322' }} />остановка (цвет = причина)</span>
        <span><i style={{ background: STATE_COLOR.BREAK }} />перерыв</span>
        <span><i style={{ background: STATE_COLOR.NO_SIGNAL }} />нет связи</span>
      </div>
    </div>
  )
}
