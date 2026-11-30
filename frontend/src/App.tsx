import { DownloadOutlined, PlayCircleFilled, ReloadOutlined, UploadOutlined, UserOutlined } from '@ant-design/icons'
import { App as AntApp, Button, Input, Segmented, Select, Spin, Upload } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { type ShiftSummary, type ShiftView, api, primaryChoice } from './api'
import { ShiftTimeline } from './components/ShiftTimeline'
import { Summary } from './components/Summary'
import { StopPanel } from './components/StopPanel'
import { DoneCard } from './components/DoneCard'
import { Logo } from './components/Logo'
import { Machines } from './components/Machines'

const key = (s: { machine_id: string; shift_id: string }) => `${s.machine_id}/${s.shift_id}`

// Роли без логина (прототип): переключатель в шапке, хранится в браузере; сервер роль не проверяет.
// мастер — разбор смены и решения; админ — то же + экран «Станки», импорт CSV, эмулятор, сброс демо
type Role = 'master' | 'admin'
const ROLE_KEY = 'oee-role'
const loadRole = (): Role => { try { return localStorage.getItem(ROLE_KEY) === 'admin' ? 'admin' : 'master' } catch { return 'master' } }

export default function App() {
  const { message } = AntApp.useApp()
  const [shifts, setShifts] = useState<ShiftSummary[]>([])
  const [current, setCurrent] = useState<string>()
  const [view, setView] = useState<ShiftView>()
  const [stopId, setStopId] = useState<string>()
  const [saving, setSaving] = useState(false)
  const [user, setUser] = useState(() => localStorage.getItem('oee-user') ?? 'Мастер смены')
  const [error, setError] = useState<string>()
  const [loading, setLoading] = useState(false)
  const [comment, setComment] = useState('')
  const [demo, setDemo] = useState(false)  // публичное демо: можно сбросить данные
  const [editing, setEditing] = useState(false)  // правка уже разобранной смены
  const [mode, setMode] = useState<'shift' | 'machines'>('shift')  // разбор смены | аналитика станков
  const [role, setRole] = useState<Role>(loadRole)
  const isAdmin = role === 'admin'
  const changeRole = (r: Role) => {
    setRole(r)
    if (r === 'master') setMode('shift')  // «Станки» — только админу
    try { localStorage.setItem(ROLE_KEY, r) } catch { /* приватный режим */ }
  }
  const panelRef = useRef<HTMLDivElement>(null)

  const loadShifts = useCallback(async () => {
    const list = await api.shifts()
    setShifts(list)
    setCurrent((c) => c ?? (list[0] && key(list[0])))
  }, [])

  useEffect(() => {
    loadShifts().catch((e) => setError(String(e)))
    api.health().then((h) => setDemo(!!h.demo)).catch(() => {})
  }, [loadShifts])

  useEffect(() => {
    if (!current) return
    const [m, s] = current.split('/')
    setLoading(true)  // старый экран остаётся до прихода нового — без мигания
    setEditing(false)
    api.shift(m, s).then((v) => {
      setView(v)
      setStopId((v.stops.find((x) => !x.confirmed) ?? v.stops[0])?.record_id)
    }).catch((e) => setError(String(e))).finally(() => setLoading(false))
  }, [current])

  useEffect(() => setComment(''), [stopId])

  // выбрать остановку и показать панель, если она за краем экрана
  const selectStop = useCallback((id: string) => {
    setStopId(id)
    setEditing(true)
    requestAnimationFrame(() => {
      const el = panelRef.current
      if (!el) return
      const r = el.getBoundingClientRect()
      if (r.top < 60 || r.top > window.innerHeight - 120) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    })
  }, [])

  const goToOpenStops = () => {
    const first = view?.stops.find((x) => !x.confirmed) ?? view?.stops[0]
    if (first) selectStop(first.record_id)
  }

  // живые обновления: сервер сообщает, какая смена изменилась -> перечитываем (не чаще раза в 400 мс)
  const currentRef = useRef(current)
  currentRef.current = current
  useEffect(() => {
    let es: EventSource | undefined
    let timer: number | undefined
    let retry: number | undefined
    let closed = false
    const known = new Set<string>()

    const onMessage = (e: MessageEvent) => {
      const msg = JSON.parse(e.data) as { machine_id: string; shift_id: string }
      const k = key(msg)
      if (!known.has(k)) { known.add(k); loadShifts().catch(() => {}) }
      if (k !== currentRef.current || timer) return
      timer = window.setTimeout(async () => {
        timer = undefined
        const [m, s] = k.split('/')
        const v = await api.shift(m, s).catch(() => undefined)
        if (!v || key(v.summary) !== currentRef.current) return
        setView(v)
        setStopId((id) => id ?? v.stops[0]?.record_id)
        setShifts((list) => list.map((x) => (key(x) === k ? v.summary : x)))
      }, 400)
    }

    // после HTTP-ошибки EventSource не переподключается сам -> пересоздаём
    const connect = () => {
      if (closed) return
      es = new EventSource('/api/stream')
      es.onmessage = onMessage
      es.onopen = () => setError(undefined)
      es.onerror = () => {
        if (es?.readyState === EventSource.CLOSED) retry = window.setTimeout(connect, 3000)
      }
    }
    connect()
    return () => { closed = true; es?.close(); window.clearTimeout(timer); window.clearTimeout(retry) }
  }, [loadShifts])

  const startEmulator = async () => {
    try {
      const r = await api.emulatorStart(300)
      await loadShifts()
      setCurrent(key(r))
      message.info('Эмулятор запущен: смена идёт вживую')
    } catch (e) { message.error(String(e)) }
  }

  const resetDemo = async () => {
    try {
      await api.demoReset()
      await loadShifts()
      const cur = current
      setCurrent(undefined)
      setTimeout(() => setCurrent(cur), 0)  // перечитать текущую смену
      message.success('Демо сброшено: исходные данные смен')
    } catch (e) { message.error(String(e)) }
  }

  const decide = async (category: string) => {
    if (!view || !stopId || saving) return
    setSaving(true)
    try {
      const v = await api.decide(view.summary.machine_id, view.summary.shift_id, stopId, { category, user, comment })
      setView(v)
      setShifts((list) => list.map((x) => (key(x) === key(v.summary) ? v.summary : x)))
      const next = v.stops.find((s) => !s.confirmed)  // сразу к следующей нерешённой
      if (next) {
        message.success(`Сохранено: ${category}. Следующая остановка ${next.start.slice(11, 16)}`)
        setStopId(next.record_id)
      } else {
        setEditing(false)  // всё подтверждено -> финальная карточка
        message.success('Смена разобрана ✓')
      }
    } catch (e) {
      message.error(String(e))
    } finally {
      setSaving(false)
    }
  }

  const stop = view?.stops.find((s) => s.record_id === stopId)
  const done = !!view && view.stops.length > 0 && view.summary.open_stops === 0 && !editing
  const nextShift = shifts.find((x) => x.open_stops > 0 && key(x) !== current)

  // клавиатура: ↑↓ — остановки, Enter — подтвердить, 1–4 — категория
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (!view || !stop || t.closest('input, textarea, .ant-select') || e.ctrlKey || e.metaKey || e.altKey) return
      if (e.key === 'Escape' && view.summary.open_stops === 0) { setEditing(false); return }  // назад к итогу
      if (done && e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return  // в финале решения не меняем случайно
      const i = view.stops.findIndex((x) => x.record_id === stop.record_id)
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        const n = view.stops[i + (e.key === 'ArrowDown' ? 1 : -1)]
        if (n) { e.preventDefault(); selectStop(n.record_id) }
      } else if (e.key === 'Enter') {
        const p = primaryChoice(stop)
        if (p) { e.preventDefault(); decide(p) }
      } else if (/^[1-9]$/.test(e.key) && view.categories[+e.key - 1]) {
        e.preventDefault(); decide(view.categories[+e.key - 1])
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const sm = view?.summary
  return (
    <>
      <header className="topbar">
        <div className="logo"><Logo height={24} /></div>
        {isAdmin && <Segmented value={mode} onChange={(v) => setMode(v as 'shift' | 'machines')}
          options={[{ value: 'shift', label: 'Разбор смены' }, { value: 'machines', label: 'Станки' }]} />}
        {mode === 'shift' && <Select style={{ width: 400, maxWidth: '100%' }} value={current} onChange={setCurrent} placeholder="Выберите смену"
          options={shifts.map((s) => ({
            value: key(s),
            label: <span>{s.in_progress && <b style={{ color: '#16a34a' }}>● LIVE · </b>}{s.machine_id} · {s.shift_id} · {s.product} · {s.start.slice(0, 10)}{s.open_stops > 0 && <span style={{ color: '#d48806' }}> · открыто {s.open_stops}</span>}</span>,
          }))} />}
        <div className="topbar-right">
          <Segmented value={role} onChange={(v) => changeRole(v as Role)} title="Роль (без входа — прототип)"
            options={[{ value: 'master', label: 'Мастер' }, { value: 'admin', label: 'Админ' }]} />
          <Input style={{ width: 170, borderRadius: 999 }} value={user} prefix={<UserOutlined style={{ color: '#a3a3a3' }} />}
            onChange={(e) => { setUser(e.target.value); try { localStorage.setItem('oee-user', e.target.value) } catch { /* приватный режим */ } }} />
          {isAdmin && <Upload multiple accept=".csv" showUploadList={false} beforeUpload={() => false}
            onChange={async ({ fileList }) => {
              const files = fileList.map((f) => f.originFileObj).filter(Boolean) as File[]
              if (files.length === 0 || files.length !== fileList.length) return
              try {
                await api.importCsv(files)
                message.success('Данные загружены')
                await loadShifts()
              } catch (e) { message.error(String(e)) }
            }}>
            <Button icon={<UploadOutlined />}>CSV</Button>
          </Upload>}
          {sm && mode === 'shift' && <Button icon={<DownloadOutlined />} href={api.exportUrl(sm.machine_id, sm.shift_id)}>Выгрузка для 1С</Button>}
          {isAdmin && demo && <Button icon={<ReloadOutlined />} onClick={resetDemo} title="Вернуть исходные данные (для проверки жюри)">Сбросить демо</Button>}
          {isAdmin && <Button type="primary" icon={<PlayCircleFilled />} onClick={startEmulator}>Эмулятор ТПА</Button>}
        </div>
      </header>

      {error && <div className="notice" style={{ margin: 12, borderColor: '#ffccc7', background: '#fff2f0' }}><b>Нет связи с сервером.</b> {error}</div>}
      {isAdmin && mode === 'machines' ? <Machines onOpen={(m, s) => { setCurrent(`${m}/${s}`); setMode('shift') }} /> : !view ? <Spin size="large" style={{ display: 'block', marginTop: 80 }} /> : (
        <div className="app" style={{ opacity: loading ? 0.5 : 1, transition: 'opacity .2s' }}>
          <Summary v={view} onStops={goToOpenStops} />

          <main className="work">
            <div className="work-head">
              <h1>Разбор смены</h1>
              {view.summary.in_progress && <span className="pill"><span className="dot" style={{ background: '#22c55e' }} />Смена идёт вживую</span>}
              {view.summary.open_stops > 0
                ? <button className="pill pill-cta" onClick={goToOpenStops}><span className="dot" style={{ background: '#d48806' }} />Ждут решения: {view.summary.open_stops}</button>
                : view.stops.length > 0 && <span className="pill"><span className="dot" style={{ background: '#22c55e' }} />Все разобраны ✓</span>}
              {/* покрытие = (плановое время − Σ NO_SIGNAL) / плановое время */}
              {view.times.coverage < 1 && !view.summary.in_progress && (
                <span className="pill"><span className="dot" style={{ background: '#a3a3a3' }} />Нет связи {Math.round(view.times.no_signal_min)} мин — данные неполные</span>
              )}
              {!done && <span className="hint" style={{ marginLeft: 'auto' }}><kbd>↑</kbd><kbd>↓</kbd> выбор · <kbd>Enter</kbd> подтвердить · <kbd>1</kbd>–<kbd>4</kbd> категория</span>}
            </div>

            {/* итог смены (backend/app/domain/insight.py): факты считает код — недовыпуск, главная потеря в штуках
                (минуты STOP × 60 / время на изделие), медленные циклы, нет связи; LLM только формулирует фразу */}
            <div className="insight">
              <div className="insight-title">{view.output.shortfall > 0 ? "Почему не выполнили план" : "Итог смены"} {view.insight.pending && <Spin size="small" />}</div>
              <div className="insight-text">{view.insight.text}</div>
            </div>

            <ShiftTimeline v={view} selected={done ? undefined : stopId} onSelect={selectStop} />

            <div ref={panelRef} className="panel-wrap" style={{ marginTop: 12 }}>
              {done ? (
                <DoneCard v={view} next={nextShift} exportUrl={api.exportUrl(view.summary.machine_id, view.summary.shift_id)}
                  onEdit={selectStop} onNext={() => nextShift && setCurrent(key(nextShift))} />
              ) : (() => {
                const i = view.stops.findIndex((x) => x.record_id === stopId)
                const prev = view.stops[i - 1], next = view.stops[i + 1]
                return (
                  <StopPanel stop={stop} categories={view.categories} user={user} saving={saving}
                    comment={comment} onComment={setComment} onDecide={decide}
                    position={{ index: Math.max(i, 0), total: view.stops.length }}
                    onPrev={prev && (() => selectStop(prev.record_id))}
                    onNext={next && (() => selectStop(next.record_id))} />
                )
              })()}
            </div>
          </main>
        </div>
      )}
    </>
  )
}
