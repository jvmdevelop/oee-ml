import { CheckCircleFilled, DownloadOutlined, RightOutlined } from '@ant-design/icons'
import { Button } from 'antd'
import { CATEGORY_COLOR, type ShiftSummary, type ShiftView, hhmm, num } from '../api'

interface Props {
  v: ShiftView
  next?: ShiftSummary  // следующая смена, где есть нерешённые остановки
  exportUrl: string
  onEdit: (stopId: string) => void
  onNext: () => void
}

// Финал разбора: всё подтверждено — что решили и куда дальше
export function DoneCard({ v, next, exportUrl, onEdit, onNext }: Props) {
  return (
    <div className="box">
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <CheckCircleFilled style={{ color: '#389e0d', fontSize: 22 }} />
        <div style={{ fontSize: 20, fontWeight: 700, letterSpacing: '-0.03em' }}>Смена разобрана</div>
      </div>
      <div className="kpi-sub" style={{ marginTop: 4 }}>
        Все остановки ({v.stops.length}) подтверждены мастером. Причины сохранены и попадут в выгрузку для 1С.
      </div>

      <div style={{ marginTop: 14 }}>
        {v.stops.map((s) => (
          <div key={s.record_id} className="done-row">
            <span className="num" style={{ fontWeight: 600 }}>{hhmm(s.start)}–{hhmm(s.end)}</span>
            <span className="num kpi-sub" style={{ margin: 0 }}>{num(s.minutes)} мин</span>
            <span className="pill" style={{ padding: '2px 10px', fontSize: 13 }}>
              <span className="dot" style={{ background: CATEGORY_COLOR[s.category] }} />{s.category}
            </span>
            <span className="kpi-sub" style={{ margin: 0 }}>{s.decision?.user}</span>
            <Button type="link" size="small" style={{ marginLeft: 'auto' }} onClick={() => onEdit(s.record_id)}>изменить</Button>
          </div>
        ))}
      </div>

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 16 }}>
        {next ? (
          <Button type="primary" size="large" onClick={onNext} style={{ height: 46 }}>
            Следующая смена: {next.machine_id} · {next.shift_id} · ждут решения {next.open_stops} <RightOutlined />
          </Button>
        ) : (
          <span className="pill"><span className="dot" style={{ background: '#22c55e' }} />Все смены разобраны</span>
        )}
        <Button size="large" icon={<DownloadOutlined />} href={exportUrl} style={{ height: 46 }}>Выгрузка для 1С</Button>
      </div>
    </div>
  )
}
