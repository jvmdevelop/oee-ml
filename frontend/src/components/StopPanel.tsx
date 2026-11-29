import { CheckOutlined, ExclamationCircleOutlined, RobotOutlined, ToolOutlined, UserOutlined } from '@ant-design/icons'
import { Button, Empty, Input, Spin, Timeline } from 'antd'
import { useState } from 'react'
import { CATEGORY_COLOR, type StopOut, hhmm, num } from '../api'

const REASON: Record<string, string> = {
  agree: 'записи согласны',
  note_refines: 'заметка уточняет',
  machine_only: 'только станок',
  conflict: 'противоречие',
  no_info: 'причина не названа',
}

interface Props {
  stop?: StopOut
  categories: string[]
  user: string
  saving: boolean
  onDecide: (category: string, comment: string) => void
}

const Dot = ({ c }: { c: string }) => <span className="dot" style={{ background: CATEGORY_COLOR[c] }} />

export function StopPanel({ stop, categories, user, saving, onDecide }: Props) {
  const [comment, setComment] = useState('')
  if (!stop) return <div className="box"><Empty description="Выберите остановку на ленте или в списке" /></div>
  const ai = stop.ai

  return (
    <div className="box">
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 12, flexWrap: 'wrap' }}>
        <div style={{ fontSize: 20, fontWeight: 700, letterSpacing: '-0.03em' }} className="num">
          {hhmm(stop.start)}–{hhmm(stop.end)} · {num(stop.minutes)} мин
        </div>
        <span className="mono kpi-sub" style={{ marginLeft: 'auto' }}>{stop.record_id}</span>
      </div>

      <div style={{ marginTop: 8 }}>
        <div className="record">
          <div className="record-label"><ToolOutlined /> Станок</div>
          <div>
            {stop.machine.length ? stop.machine.map((m) => <div key={m.record_id} className="quote"><span className="num kpi-sub">{hhmm(m.start)}</span> «{m.text}»</div>) : <i className="kpi-sub">нет сообщения</i>}
            {ai.machine_label && <div className="kpi-sub">классификатор → {ai.machine_label}</div>}
          </div>
        </div>
        <div className="record">
          <div className="record-label"><UserOutlined /> Мастер</div>
          <div>
            {stop.master.length ? stop.master.map((n) => <div key={n.record_id} className="quote"><span className="num kpi-sub">{hhmm(n.start)}–{n.end && hhmm(n.end)}</span> «{n.text}»</div>) : <i className="kpi-sub">нет заметки</i>}
            {ai.master_label && <div className="kpi-sub">классификатор → {ai.master_label}</div>}
          </div>
        </div>
      </div>

      <div className="ai-box">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <RobotOutlined />
          <span className="kpi-sub" style={{ margin: 0 }}>Вероятная причина</span>
          <span className="pill" style={{ padding: '3px 12px', fontWeight: 600 }}><Dot c={ai.category} />{ai.category}</span>
          <span className="num" style={{ fontWeight: 600 }}>{Math.round(ai.confidence * 100)} %</span>
          <span className="pill muted" style={{ padding: '2px 10px', fontSize: 12, marginLeft: 'auto' }}>{REASON[ai.reason] ?? ai.reason}</span>
        </div>
        <div style={{ marginTop: 10 }}>{ai.explanation}</div>
        <div className="kpi-sub mono" style={{ fontSize: 12 }}>
          {ai.source === 'classifier' ? 'локальный классификатор' : ai.source.replace('llm:', 'LLM · ')}
          {ai.llm_pending && <span style={{ marginLeft: 10 }}><Spin size="small" /> LLM готовит объяснение…</span>}
        </div>
      </div>

      {ai.needs_clarification && !stop.confirmed && (
        <div className="notice" style={{ marginTop: 12, borderColor: '#ffd591', background: '#fffbf0' }}>
          <ExclamationCircleOutlined style={{ color: '#d48806', marginTop: 3 }} />
          <div><b>Нужно уточнить причину.</b> {ai.question || 'Записи станка и мастера расходятся.'}</div>
        </div>
      )}

      <div style={{ marginTop: 20, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 10 }}>
        Решение мастера
        {stop.decision && <span className="pill" style={{ padding: '2px 10px', fontSize: 13 }}><Dot c={stop.decision.category} />{stop.decision.category}</span>}
      </div>
      <Button type="primary" size="large" block icon={<CheckOutlined />} loading={saving} style={{ marginTop: 10, height: 46 }}
        onClick={() => onDecide(ai.category, comment)}>
        Подтвердить «{ai.category}»
      </Button>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 }}>
        {categories.filter((c) => c !== ai.category).map((c) => (
          <Button key={c} size="large" className="cat-btn" disabled={saving} onClick={() => onDecide(c, comment)}>
            <span className="pill" style={{ border: 0, padding: 0, background: 'transparent' }}><Dot c={c} />{c}</span>
          </Button>
        ))}
      </div>
      <Input.TextArea style={{ marginTop: 10 }} placeholder="Комментарий (необязательно)" value={comment}
        onChange={(e) => setComment(e.target.value)} autoSize maxLength={500} />
      <div className="kpi-sub">Сохраняется от имени: {user}</div>

      {stop.history.length > 0 && (
        <div style={{ marginTop: 20 }}>
          <div style={{ fontWeight: 600, marginBottom: 10 }}>История</div>
          <Timeline items={[...stop.history].reverse().map((d) => ({
            color: CATEGORY_COLOR[d.category],
            children: <span><span className="num kpi-sub">{hhmm(d.time)}</span> · {d.user}: <b>{d.category}</b>{d.comment && ` — ${d.comment}`}</span>,
          }))} />
        </div>
      )}
    </div>
  )
}
