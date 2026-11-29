import { CheckCircleFilled, ExclamationCircleFilled, QuestionCircleOutlined } from '@ant-design/icons'
import { CATEGORY_COLOR, type ShiftView, hhmm, num } from '../api'

export function StopList({ v, selected, onSelect }: { v: ShiftView; selected?: string; onSelect: (id: string) => void }) {
  return (
    <div className="box">
      {v.stops.length === 0 && <div className="kpi-sub" style={{ padding: 12 }}>Остановок нет</div>}
      {v.stops.map((s) => (
        <div key={s.record_id} className={`stop-item ${selected === s.record_id ? 'active' : ''}`} onClick={() => onSelect(s.record_id)}>
          {s.confirmed
            ? <CheckCircleFilled style={{ color: '#389e0d', fontSize: 18 }} />
            : s.ai.needs_clarification
              ? <ExclamationCircleFilled style={{ color: '#d48806', fontSize: 18 }} />
              : <QuestionCircleOutlined style={{ color: '#a3a3a3', fontSize: 18 }} />}
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
              <span className="stop-time num">{hhmm(s.start)}–{hhmm(s.end)}</span>
              <b className="num">{num(s.minutes)} мин</b>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginTop: 4 }}>
              <span className="kpi-sub" style={{ margin: 0 }}>
                {s.confirmed ? 'подтверждено' : s.ai.needs_clarification ? 'нужно уточнить' : 'ждёт решения'}
              </span>
              <span className="pill" style={{ padding: '2px 10px', fontSize: 13 }}>
                <span className="dot" style={{ background: CATEGORY_COLOR[s.category] }} />{s.category}
              </span>
            </div>
          </div>
        </div>
      ))}

    </div>
  )
}
