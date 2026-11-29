import { CheckCircleFilled, ExclamationCircleFilled, QuestionCircleOutlined } from '@ant-design/icons'
import { Card, List, Tag, Typography } from 'antd'
import { CATEGORY_COLOR, type ShiftView, hhmm, num } from '../api'

export function StopList({ v, selected, onSelect }: { v: ShiftView; selected?: string; onSelect: (id: string) => void }) {
  const total = Object.values(v.minutes_by_category).reduce((a, b) => a + b, 0)
  return (
    <Card size="small" title={`Остановки · ${num(total)} мин`}>
      <List
        dataSource={v.stops}
        renderItem={(s) => (
          <List.Item
            onClick={() => onSelect(s.record_id)}
            style={{ cursor: 'pointer', padding: '10px 8px', borderRadius: 6, background: selected === s.record_id ? '#e6f4ff' : undefined }}
          >
            <List.Item.Meta
              avatar={s.confirmed
                ? <CheckCircleFilled style={{ color: '#389e0d', fontSize: 20 }} />
                : s.ai.needs_clarification
                  ? <ExclamationCircleFilled style={{ color: '#d48806', fontSize: 20 }} />
                  : <QuestionCircleOutlined style={{ color: '#8c8c8c', fontSize: 20 }} />}
              title={<span>{hhmm(s.start)}–{hhmm(s.end)} · <b>{num(s.minutes)} мин</b></span>}
              description={<span>
                <Tag color={CATEGORY_COLOR[s.category]}>{s.category}</Tag>
                {s.confirmed ? 'подтверждено' : s.ai.needs_clarification ? 'нужно уточнить' : 'подсказка ИИ'}
              </span>}
            />
          </List.Item>
        )}
      />
      <Typography.Title level={5} style={{ marginTop: 12 }}>Минуты по причинам</Typography.Title>
      {Object.entries(v.minutes_by_category).map(([cat, min]) => (
        <div key={cat} style={{ display: 'flex', alignItems: 'center', gap: 8, margin: '4px 0' }}>
          <span style={{ width: 120 }}>{cat}</span>
          <div style={{ flex: 1, background: '#f5f5f5', borderRadius: 4, height: 14 }}>
            <div style={{ width: `${total ? (min / total) * 100 : 0}%`, background: CATEGORY_COLOR[cat], height: '100%', borderRadius: 4, transition: 'width .4s' }} />
          </div>
          <b style={{ width: 52, textAlign: 'right' }}>{num(min)} мин</b>
        </div>
      ))}
    </Card>
  )
}
