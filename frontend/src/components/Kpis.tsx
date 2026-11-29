import { Card, Col, Progress, Row, Statistic, Tooltip } from 'antd'
import { type ShiftView, num, pct } from '../api'

export function Kpis({ v }: { v: ShiftView }) {
  const o = v.output
  const parts = [
    { label: 'Доступность', value: v.oee.availability, hint: `работа ${num(v.times.run_min)} из ${num(v.times.planned_min * v.times.coverage)} мин` },
    { label: 'Производительность', value: v.oee.performance, hint: `идеальное время / фактическая работа` },
    { label: 'Качество', value: v.oee.quality, hint: `годные ${num(o.good)} из ${num(o.total)}` },
  ]
  return (
    <Row gutter={[12, 12]}>
      <Col xs={12} md={6}><Card size="small"><Statistic groupSeparator=" " title="План годных" value={o.target_good} /></Card></Col>
      <Col xs={12} md={6}><Card size="small"><Statistic groupSeparator=" " title="Факт годных" value={o.good} /></Card></Col>
      <Col xs={12} md={6}>
        <Card size="small">
          <Statistic groupSeparator=" " title="Недовыпуск" value={o.shortfall} valueStyle={{ color: o.shortfall ? '#cf1322' : '#389e0d' }} />
        </Card>
      </Col>
      <Col xs={12} md={6}><Card size="small"><Statistic groupSeparator=" " title="Брак" value={o.rejected} suffix={`из ${num(o.total)}`} /></Card></Col>
      <Col xs={24} md={6}>
        <Card size="small" style={{ textAlign: 'center' }}>
          <Progress type="dashboard" percent={+(v.oee.oee * 100).toFixed(1)} size={110}
            format={() => <span style={{ fontSize: 26, fontWeight: 600 }}>{pct(v.oee.oee, 0)}</span>} />
          <div style={{ fontWeight: 600 }}>OEE</div>
        </Card>
      </Col>
      {parts.map((p) => (
        <Col xs={24} md={6} key={p.label}>
          <Tooltip title={p.hint}>
            <Card size="small">
              <Statistic groupSeparator=" " title={p.label} value={pct(p.value, 2)} />
              <Progress percent={p.value * 100} showInfo={false} size="small" />
            </Card>
          </Tooltip>
        </Col>
      ))}
    </Row>
  )
}
