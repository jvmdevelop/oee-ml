import { CheckOutlined, RobotOutlined, ToolOutlined, UserOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Descriptions, Empty, Input, Space, Spin, Tag, Timeline, Typography } from 'antd'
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

export function StopPanel({ stop, categories, user, saving, onDecide }: Props) {
  const [comment, setComment] = useState('')
  if (!stop) return <Card><Empty description="Выберите остановку на ленте или в списке" /></Card>
  const ai = stop.ai

  return (
    <Card title={<span>Остановка {hhmm(stop.start)}–{hhmm(stop.end)} · <b>{num(stop.minutes)} мин</b></span>}
      extra={<Typography.Text type="secondary">{stop.record_id}</Typography.Text>}>
      <Descriptions column={1} size="small" bordered>
        <Descriptions.Item label={<span><ToolOutlined /> Станок</span>}>
          {stop.machine.length ? stop.machine.map((m) => <div key={m.record_id}>{hhmm(m.start)} · «{m.text}»</div>) : <i>нет сообщения</i>}
          {ai.machine_label && <Tag style={{ marginTop: 4 }}>→ {ai.machine_label}</Tag>}
        </Descriptions.Item>
        <Descriptions.Item label={<span><UserOutlined /> Мастер</span>}>
          {stop.master.length ? stop.master.map((n) => <div key={n.record_id}>{hhmm(n.start)}–{n.end && hhmm(n.end)} · «{n.text}»</div>) : <i>нет заметки</i>}
          {ai.master_label && <Tag style={{ marginTop: 4 }}>→ {ai.master_label}</Tag>}
        </Descriptions.Item>
      </Descriptions>

      <Card size="small" style={{ marginTop: 12, background: '#f6ffed' }}
        title={<span><RobotOutlined /> Вероятная причина: <Tag color={CATEGORY_COLOR[ai.category]} style={{ fontSize: 14 }}>{ai.category}</Tag> {Math.round(ai.confidence * 100)} %</span>}
        extra={<Tag>{REASON[ai.reason] ?? ai.reason}</Tag>}>
        <Typography.Paragraph style={{ margin: 0 }}>{ai.explanation}</Typography.Paragraph>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {ai.source === 'classifier' ? 'локальный классификатор' : ai.source.replace('llm:', 'LLM ')}
        </Typography.Text>
        {ai.llm_pending && <Typography.Text type="secondary" style={{ fontSize: 12, marginLeft: 8 }}><Spin size="small" /> LLM готовит объяснение…</Typography.Text>}
      </Card>

      {ai.needs_clarification && !stop.confirmed && (
        <Alert style={{ marginTop: 12 }} type="warning" showIcon message="Нужно уточнить причину" description={ai.question || 'Записи станка и мастера расходятся.'} />
      )}

      <Typography.Title level={5} style={{ marginTop: 16 }}>
        Решение мастера {stop.decision && <Tag color={CATEGORY_COLOR[stop.decision.category]}>{stop.decision.category}</Tag>}
      </Typography.Title>
      <Space direction="vertical" style={{ width: '100%' }}>
        <Button type="primary" size="large" block icon={<CheckOutlined />} loading={saving}
          onClick={() => onDecide(ai.category, comment)}>
          Подтвердить «{ai.category}»
        </Button>
        <Space wrap>
          {categories.filter((c) => c !== ai.category).map((c) => (
            <Button key={c} size="large" disabled={saving} onClick={() => onDecide(c, comment)}
              style={{ borderColor: CATEGORY_COLOR[c], color: CATEGORY_COLOR[c] }}>
              {c}
            </Button>
          ))}
        </Space>
        <Input.TextArea placeholder="Комментарий (необязательно)" value={comment} onChange={(e) => setComment(e.target.value)} autoSize maxLength={500} />
        <Typography.Text type="secondary">Решение сохраняется от имени: {user}</Typography.Text>
      </Space>

      {stop.history.length > 0 && (
        <>
          <Typography.Title level={5} style={{ marginTop: 16 }}>История</Typography.Title>
          <Timeline items={[...stop.history].reverse().map((d) => ({
            color: CATEGORY_COLOR[d.category],
            children: <span>{hhmm(d.time)} · {d.user}: <b>{d.category}</b>{d.comment && ` — ${d.comment}`}</span>,
          }))} />
        </>
      )}
    </Card>
  )
}
