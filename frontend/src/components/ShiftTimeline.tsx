import { Card, Space, Tooltip } from 'antd'
import { CATEGORY_COLOR, type ShiftView, hhmm } from '../api'

const STATE_COLOR: Record<string, string> = { RUN: '#52c41a', BREAK: '#bfbfbf', NO_SIGNAL: 'repeating-linear-gradient(45deg, #8c8c8c 0 4px, #fff 4px 8px)' }
const STATE_LABEL: Record<string, string> = { RUN: 'работа', STOP: 'остановка (цвет = причина)', BREAK: 'перерыв', NO_SIGNAL: 'нет связи' }

export function ShiftTimeline({ v, selected, onSelect }: { v: ShiftView; selected?: string; onSelect: (id: string) => void }) {
  const t0 = Date.parse(v.summary.start)
  const span = Date.parse(v.summary.end) - t0
  const x = (iso: string) => ((Date.parse(iso) - t0) / span) * 100
  const stopCat = Object.fromEntries(v.stops.map((s) => [s.record_id, s.category]))
  const startHour = Number(v.summary.start.slice(11, 13))  // локальное время завода
  const hours = Array.from({ length: Math.round(span / 3.6e6) + 1 }, (_, i) => i)

  return (
    <Card size="small" title="Лента смены" extra={
      <Space size="middle" wrap>
        {['RUN', 'STOP', 'BREAK', 'NO_SIGNAL'].map((s) => (
          <span key={s}><span style={{ display: 'inline-block', width: 10, height: 10, background: STATE_COLOR[s] ?? '#cf1322', marginRight: 4 }} />{STATE_LABEL[s]}</span>
        ))}
      </Space>
    }>
      <div style={{ position: 'relative', height: 44, background: '#fafafa', borderRadius: 6 }}>
        {v.states.map((s) => {
          const isStop = s.state === 'STOP'
          return (
            <Tooltip key={s.record_id} title={`${STATE_LABEL[s.state] ?? s.state} ${hhmm(s.start)}–${hhmm(s.end)}${isStop ? ` · ${stopCat[s.record_id]}` : ''}`}>
              <div
                onClick={() => isStop && onSelect(s.record_id)}
                style={{
                  position: 'absolute', left: `${x(s.start)}%`, width: `${x(s.end) - x(s.start)}%`,
                  top: isStop ? 0 : 8, bottom: isStop ? 0 : 8,
                  background: isStop ? CATEGORY_COLOR[stopCat[s.record_id]] ?? '#cf1322' : STATE_COLOR[s.state] ?? '#999',
                  cursor: isStop ? 'pointer' : 'default',
                  outline: selected === s.record_id ? '3px solid #000' : undefined,
                  borderRadius: isStop ? 4 : 0,
                }}
              />
            </Tooltip>
          )
        })}
      </div>
      <div style={{ position: 'relative', height: 18, fontSize: 12, color: '#8c8c8c' }}>
        {hours.map((h) => (
          <span key={h} style={{ position: 'absolute', left: `${(h * 3.6e6 / span) * 100}%`, transform: 'translateX(-50%)' }}>
            {String((startHour + h) % 24).padStart(2, '0')}:00
          </span>
        ))}
      </div>
    </Card>
  )
}
