import { Tooltip } from 'antd'
import { CATEGORY_COLOR, type ShiftView, hhmm } from '../api'

const STATE_COLOR: Record<string, string> = {
  RUN: '#52c41a',
  BREAK: '#d4d4d4',
  NO_SIGNAL: 'repeating-linear-gradient(45deg, #a3a3a3 0 4px, #fff 4px 8px)',
}
const SLOW = 'repeating-linear-gradient(90deg, #D48806 0 6px, #F0B95A 6px 9px)'
const STATE_LABEL: Record<string, string> = { RUN: 'работа', STOP: 'остановка', BREAK: 'перерыв', NO_SIGNAL: 'нет связи' }

// Лента смены: интервалы STATE из events как есть (RUN / STOP / BREAK / NO_SIGNAL), без пересчёта.
// Цвет остановки — её категория: последний DECISION мастера, без решения — подсказка ИИ.
// Медленные циклы (v.slow, backend/app/domain/cycles.py): серии CYCLE подряд с duration_s > идеальный цикл × 1,05;
//   −шт = Σ (duration_s − идеальный цикл) / время на изделие.
export function ShiftTimeline({ v, selected, onSelect }: { v: ShiftView; selected?: string; onSelect: (id: string) => void }) {
  const t0 = Date.parse(v.summary.start)
  const span = Date.parse(v.summary.end) - t0
  const pos = (iso: string) => ((Date.parse(iso) - t0) / span) * 100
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
                  left: `${pos(s.start)}%`, width: `${pos(s.end) - pos(s.start)}%`,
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
      {v.slow.length > 0 && (
        <div className="track-slow">
          {v.slow.map((sl) => (
            <Tooltip key={sl.start} title={`Медленные циклы ${hhmm(sl.start)}–${hhmm(sl.end)}: ${sl.cycles} циклов по ${Math.round(sl.avg_cycle_s)} с вместо ${Math.round(sl.ideal_cycle_s)} · −${Math.round(sl.lost_pieces)} шт`}>
              <div style={{ left: `${pos(sl.start)}%`, width: `${Math.max(pos(sl.end) - pos(sl.start), 0.4)}%` }} />
            </Tooltip>
          ))}
        </div>
      )}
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
        {v.slow.length > 0 && <span><i style={{ background: SLOW }} />медленные циклы</span>}
        <span><i style={{ background: STATE_COLOR.NO_SIGNAL }} />нет связи</span>
      </div>
    </div>
  )
}
