import { CheckCircleFilled, CheckOutlined, ExclamationCircleOutlined, HistoryOutlined, LeftOutlined, RightOutlined, ToolOutlined, UserOutlined } from '@ant-design/icons'
import { Button, Empty, Input, Spin, Timeline } from 'antd'
import { CATEGORY_COLOR, type StopOut, conflictChoices, hhmm, num, primaryChoice } from '../api'

interface Props {
  stop?: StopOut
  categories: string[]
  user: string
  saving: boolean
  comment: string
  onComment: (v: string) => void
  onDecide: (category: string) => void
  position: { index: number; total: number }
  onPrev?: () => void
  onNext?: () => void
}


// 2 раза, 5 раз
const times = (n: number) => (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? 'раза' : 'раз')

const GENERIC = 'Уточните причину остановки.'
function clarifyText(stop: StopOut): string {
  const { ai } = stop
  if (ai.question && ai.question !== GENERIC) return ai.question
  if (ai.reason === 'conflict') return `Станок указывает на «${ai.machine_label}», мастер — на «${ai.master_label}». Что было на самом деле?`
  if (ai.reason === 'no_info') return 'Ни станок, ни мастер не назвали причину. Выберите категорию по факту.'
  if (ai.reason === 'machine_only') return 'Заметка мастера не называет причину — проверьте вывод по сообщению станка.'
  return GENERIC
}

const Dot = ({ c }: { c: string }) => <span className="dot" style={{ background: CATEGORY_COLOR[c] }} />

const Key = ({ k }: { k: string }) => <kbd style={{ marginLeft: 'auto' }}>{k}</kbd>

export function StopPanel({ stop, categories, user, saving, comment, onComment, onDecide, position, onPrev, onNext }: Props) {
  if (!stop) return <div className="box"><Empty description={position.total ? 'Выберите остановку на ленте' : 'Остановок нет'} /></div>
  const ai = stop.ai

  return (
    <div className="box">
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        {/* минуты — по границам интервала STATE=STOP (ts_end − ts); заметка мастера длительность не меняет */}
        <div style={{ fontSize: 20, fontWeight: 700, letterSpacing: '-0.03em' }} className="num">
          {hhmm(stop.start)}–{hhmm(stop.end)} · {num(stop.minutes)} мин
        </div>
        {stop.confirmed
          ? <span className="kpi-sub" style={{ margin: 0, color: '#389e0d' }}><CheckCircleFilled /> подтверждено</span>
          : ai.needs_clarification
            ? <span className="kpi-sub" style={{ margin: 0, color: '#d48806' }}><ExclamationCircleOutlined /> нужно уточнить</span>
            : <span className="kpi-sub" style={{ margin: 0 }}>ждёт решения</span>}
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 6 }}>
          <span className="kpi-sub num" style={{ margin: 0 }}>{position.index + 1} из {position.total}</span>
          <Button shape="circle" size="small" icon={<LeftOutlined />} disabled={!onPrev} onClick={onPrev} aria-label="Предыдущая остановка" />
          <Button shape="circle" size="small" icon={<RightOutlined />} disabled={!onNext} onClick={onNext} aria-label="Следующая остановка" />
        </div>
      </div>

      <div style={{ marginTop: 8 }}>
        <div className="record">
          <div className="record-label"><ToolOutlined /> Станок</div>
          <div>
            {stop.machine.length ? stop.machine.map((m) => <div key={m.record_id} className="quote"><span className="num kpi-sub">{hhmm(m.start)}</span> «{m.text}»</div>) : <i className="kpi-sub">нет сообщения</i>}
          </div>
        </div>
        <div className="record">
          <div className="record-label"><UserOutlined /> Мастер</div>
          <div>
            {stop.master.length ? stop.master.map((n) => <div key={n.record_id} className="quote"><span className="num kpi-sub">{hhmm(n.start)}–{n.end && hhmm(n.end)}</span> «{n.text}»</div>) : <i className="kpi-sub">нет заметки</i>}
          </div>
        </div>
      </div>

      <div className="ai-box">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <span className="kpi-sub" style={{ margin: 0 }}>Вероятная причина</span>
          <span className="pill" style={{ padding: '3px 12px', fontWeight: 600 }}><Dot c={ai.category} />{ai.category}</span>
          {/* уверенность — вероятность класса у классификатора (TF-IDF + LogReg); при расхождении станка и мастера снижается (backend/app/ai/resolver.py). На OEE не влияет */}
          <span className="num kpi-sub" style={{ margin: 0 }}>уверенность {Math.round(ai.confidence * 100)} %</span>
          {ai.llm_pending && <Spin size="small" style={{ marginLeft: 'auto' }} />}
        </div>
        <div style={{ marginTop: 10 }}>{ai.explanation}</div>
        {/* повторяемость (backend/app/domain/insight.py: find_repeat): остановки этого станка во всех сменах
            с той же категорией (DECISION, без решения — классификатор); показываем, если смен ≥ 2; минуты — Σ STOP */}
        {stop.repeat && (
          <div className="repeat">
            <HistoryOutlined />
            <span>Повторяется: <b>{stop.repeat.category}</b> на этом станке {stop.repeat.count} {times(stop.repeat.count)} за {stop.repeat.shifts_total} смен
              ({stop.repeat.shifts.join(', ')}), всего {Math.round(stop.repeat.total_minutes)} мин</span>
          </div>
        )}
      </div>

      {ai.needs_clarification && !stop.confirmed && (
        <div className="notice" style={{ marginTop: 12, borderColor: '#ffd591', background: '#fffbf0' }}>
          <ExclamationCircleOutlined style={{ color: '#d48806', marginTop: 3 }} />
          <div>
            <b>Нужно уточнить причину.</b> {clarifyText(stop)}
            {ai.hypothesis && (
              <div style={{ marginTop: 8 }}>
                Гипотеза: <b>{ai.hypothesis.category}</b>
                <ul className="evidence">
                  {ai.hypothesis.evidence.map((e) => (
                    <li key={e.text} className={e.supports === ai.hypothesis!.category ? 'pro' : 'con'}>
                      <span aria-hidden>{e.supports === ai.hypothesis!.category ? '+' : '−'}</span> {e.text}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}

      <div style={{ marginTop: 20, fontWeight: 600, display: 'flex', alignItems: 'center', gap: 10 }}>
        Решение мастера
        {stop.decision && <span className="pill" style={{ padding: '2px 10px', fontSize: 13 }}><Dot c={stop.decision.category} />{stop.decision.category}</span>}
      </div>
      {(() => {
        const primary = primaryChoice(stop)
        const choices = conflictChoices(stop)
        const keyOf = (c: string) => String(categories.indexOf(c) + 1)
        const rest = categories.filter((c) => c !== primary && !choices.some((x) => x.category === c))
        return (
          <>
            {primary && (
              <Button type="primary" size="large" block icon={<CheckOutlined />} loading={saving} style={{ marginTop: 10, height: 46 }}
                onClick={() => onDecide(primary)}>
                {stop.confirmed && stop.decision?.category === primary ? 'Оставить' : 'Подтвердить'} «{primary}» <kbd style={{ background: 'transparent', color: '#fff', borderColor: '#525252' }}>Enter</kbd>
              </Button>
            )}
            {choices.length > 0 && (
              <>
                <div className="kpi-sub" style={{ marginTop: 10 }}>{primary ? 'Если гипотеза неверна:' : 'Записи расходятся — выберите, кому верить:'}</div>
                <div className="choice-row">
                  {choices.map((c) => (
                    <Button key={c.label} size="large" disabled={saving} onClick={() => onDecide(c.category)}
                      style={{ borderColor: CATEGORY_COLOR[c.category] }}>
                      <span className="kpi-sub" style={{ margin: 0 }}>{c.label}</span>
                      <span className="pill" style={{ border: 0, padding: 0, background: 'transparent', fontWeight: 600, width: '100%' }}>
                        <Dot c={c.category} />{c.category}<Key k={keyOf(c.category)} />
                      </span>
                    </Button>
                  ))}
                </div>
              </>
            )}
            {!primary && choices.length === 0 && <div className="kpi-sub" style={{ marginTop: 10 }}>Причина не названа — выберите категорию:</div>}
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 10 }}>
              {rest.map((c) => (
                <Button key={c} size="large" className="cat-btn" disabled={saving} onClick={() => onDecide(c)}>
                  <span className="pill" style={{ border: 0, padding: 0, background: 'transparent' }}><Dot c={c} />{c}<kbd>{keyOf(c)}</kbd></span>
                </Button>
              ))}
            </div>
          </>
        )
      })()}
      <Input.TextArea style={{ marginTop: 10 }} placeholder="Комментарий (необязательно)" value={comment}
        onChange={(e) => onComment(e.target.value)} autoSize maxLength={500} />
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
