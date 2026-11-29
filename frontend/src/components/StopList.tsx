import { CheckCircleFilled, ExclamationCircleFilled, QuestionCircleOutlined } from '@ant-design/icons'
import { CATEGORY_COLOR, type ShiftView, hhmm, num } from '../api'

export function StopList({ v, selected, onSelect }: { v: ShiftView; selected?: string; onSelect: (id: string) => void }) {
  const total = Object.values(v.minutes_by_category).reduce((a, b) => a + b, 0)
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
          <div style={{ flex: 1 }}>
            <div className="stop-time num">{hhmm(s.start)}–{hhmm(s.end)}</div>
            <div className="kpi-sub" style={{ marginTop: 2 }}>
              {s.confirmed ? 'подтверждено' : s.ai.needs_clarification ? 'нужно уточнить' : 'подсказка ИИ'}
            </div>
          </div>
          <span className="pill" style={{ padding: '3px 10px', fontSize: 13 }}>
            <span className="dot" style={{ background: CATEGORY_COLOR[s.category] }} />{s.category}
          </span>
          <b className="num" style={{ width: 54, textAlign: 'right' }}>{num(s.minutes)} мин</b>
        </div>
      ))}

      <div style={{ borderTop: '1px solid var(--border)', marginTop: 12, paddingTop: 14 }}>
        <div style={{ fontWeight: 600, marginBottom: 6 }}>Минуты по причинам · <span className="num">{num(total)}</span></div>
        {Object.entries(v.minutes_by_category).map(([cat, min]) => (
          <div key={cat} className="cat-row">
            <span>{cat}</span>
            <div className="cat-track"><div style={{ width: `${total ? (min / total) * 100 : 0}%`, background: CATEGORY_COLOR[cat] }} /></div>
            <b className="num" style={{ textAlign: 'right' }}>{num(min)} мин</b>
          </div>
        ))}
      </div>
    </div>
  )
}
