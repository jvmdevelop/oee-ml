import { DownloadOutlined, PlayCircleFilled, UploadOutlined, UserOutlined } from '@ant-design/icons'
import { App as AntApp, Button, Input, Select, Spin, Upload } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { type ShiftSummary, type ShiftView, api, pct, primaryChoice } from './api'
import { Kpis } from './components/Kpis'
import { Losses } from './components/Losses'
import { ShiftTimeline } from './components/ShiftTimeline'
import { StopList } from './components/StopList'
import { StopPanel } from './components/StopPanel'

const key = (s: { machine_id: string; shift_id: string }) => `${s.machine_id}/${s.shift_id}`

export default function App() {
  const { message } = AntApp.useApp()
  const [shifts, setShifts] = useState<ShiftSummary[]>([])
  const [current, setCurrent] = useState<string>()
  const [view, setView] = useState<ShiftView>()
  const [stopId, setStopId] = useState<string>()
  const [saving, setSaving] = useState(false)
  const [llm, setLlm] = useState<boolean>()
  const [user, setUser] = useState(() => localStorage.getItem('oee-user') ?? 'Мастер смены')
  const [error, setError] = useState<string>()
  const [loading, setLoading] = useState(false)
  const [comment, setComment] = useState('')
  const panelRef = useRef<HTMLDivElement>(null)
  const stopsRef = useRef<HTMLDivElement>(null)

  const loadShifts = useCallback(async () => {
    const list = await api.shifts()
    setShifts(list)
    setCurrent((c) => c ?? (list[0] && key(list[0])))
  }, [])

  useEffect(() => {
    loadShifts().catch((e) => setError(String(e)))
    api.health().then((h) => setLlm(h.llm)).catch(() => setLlm(false))
  }, [loadShifts])

  useEffect(() => {
    if (!current) return
    const [m, s] = current.split('/')
    setLoading(true)  // старый экран остаётся до прихода нового — без мигания
    api.shift(m, s).then((v) => {
      setView(v)
      setStopId((v.stops.find((x) => !x.confirmed) ?? v.stops[0])?.record_id)
    }).catch((e) => setError(String(e))).finally(() => setLoading(false))
  }, [current])

  useEffect(() => setComment(''), [stopId])

  // выбрать остановку и показать панель, если она за краем экрана
  const selectStop = useCallback((id: string) => {
    setStopId(id)
    requestAnimationFrame(() => {
      const el = panelRef.current
      if (!el) return
      const r = el.getBoundingClientRect()
      if (r.top < 60 || r.top > window.innerHeight - 120) el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    })
  }, [])

  const goToOpenStops = () => {
    const first = view?.stops.find((x) => !x.confirmed) ?? view?.stops[0]
    if (first) setStopId(first.record_id)
    stopsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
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
      message.info(`Эмулятор ТПА запущен: смена ${r.shift_id}, ${r.events} событий, ×300`)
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
        message.success('Смена разобрана ✓ Все остановки подтверждены мастером')
      }
    } catch (e) {
      message.error(String(e))
    } finally {
      setSaving(false)
    }
  }

  const stop = view?.stops.find((s) => s.record_id === stopId)

  // клавиатура: ↑↓ — остановки, Enter — подтвердить, 1–4 — категория
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (!view || !stop || t.closest('input, textarea, .ant-select') || e.ctrlKey || e.metaKey || e.altKey) return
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
        <div className="logo"><span className="logo-mark">OEE</span>Разбор смены</div>
        <nav className="topbar-nav">
          <span className="active">Смена</span>
          <span>Raduga KDR · Петропавловск</span>
        </nav>
        <div className="topbar-right">
          <Input style={{ width: 170, borderRadius: 999 }} value={user} prefix={<UserOutlined style={{ color: '#a3a3a3' }} />}
            onChange={(e) => { setUser(e.target.value); try { localStorage.setItem('oee-user', e.target.value) } catch { /* приватный режим */ } }} />
          <Upload multiple accept=".csv" showUploadList={false} beforeUpload={() => false}
            onChange={async ({ fileList }) => {
              const files = fileList.map((f) => f.originFileObj).filter(Boolean) as File[]
              if (files.length === 0 || files.length !== fileList.length) return
              try {
                const r = await api.importCsv(files)
                message.success(`Загружено событий: ${r.added}`)
                await loadShifts()
              } catch (e) { message.error(String(e)) }
            }}>
            <Button icon={<UploadOutlined />}>CSV</Button>
          </Upload>
          {sm && <Button icon={<DownloadOutlined />} href={api.exportUrl(sm.machine_id, sm.shift_id)}>Выгрузка для 1С</Button>}
          <Button type="primary" icon={<PlayCircleFilled />} onClick={startEmulator}>Эмулятор ТПА</Button>
        </div>
      </header>

      <section className="hero">
        {llm !== undefined && (
          <span className="pill">
            <span className="dot" style={{ background: llm ? '#22c55e' : '#a3a3a3' }} />
            {llm ? <>ИИ: <b>классификатор + LLM NVIDIA</b></> : <>ИИ офлайн: <b>локальный классификатор</b></>}
          </span>
        )}
        <h1>Почему станок не выполнил план?</h1>
        <div className="hero-picker">
          <Select size="large" style={{ width: '100%' }} value={current} onChange={setCurrent} placeholder="Выберите смену"
            options={shifts.map((s) => ({
              value: key(s),
              label: <span>{s.in_progress && <b style={{ color: '#16a34a' }}>● LIVE · </b>}{s.machine_id} · {s.shift_id} · {s.product} · {s.start.slice(0, 10)} · OEE {pct(s.oee, 0)}{s.open_stops > 0 && <span style={{ color: '#d48806' }}> · открыто {s.open_stops}</span>}</span>,
            }))} />
        </div>
        {view && (
          <div className="chips">
            {view.summary.in_progress && <span className="pill"><span className="dot" style={{ background: '#22c55e' }} />Смена идёт · данные со станка вживую</span>}
            {view.summary.open_stops > 0
              ? <button className="pill pill-cta" onClick={goToOpenStops}>
                  <span className="dot" style={{ background: '#d48806' }} />Разобрать остановки: {view.summary.open_stops} <span aria-hidden>→</span>
                </button>
              : view.stops.length > 0 && <span className="pill"><span className="dot" style={{ background: '#22c55e' }} />Смена разобрана ✓</span>}
            {view.times.coverage < 1 && !view.summary.in_progress && (
              <span className="pill"><span className="dot" style={{ background: '#a3a3a3' }} />Покрытие данными {pct(view.times.coverage)} · нет связи {Math.round(view.times.no_signal_min)} мин</span>
            )}
            <span className="pill muted">План {view.times.planned_min.toFixed(0)} мин · работа {view.times.run_min.toFixed(0)} · простой {view.times.stop_min.toFixed(0)}</span>
          </div>
        )}
      </section>

      <main className="page">
        {error && <div className="notice" style={{ borderColor: '#ffccc7', background: '#fff2f0' }}><b>Нет связи с сервером.</b> {error}</div>}
        {!view ? <Spin size="large" style={{ display: 'block', marginTop: 40 }} /> : (
          <div style={{ opacity: loading ? 0.5 : 1, transition: 'opacity .2s' }}>
            <div className="section" style={{ marginTop: 8 }}>
              <div className="section-head"><h2>Итоги смены</h2>
                {view.summary.in_progress && <span className="hint">OEE — за прошедшее время; недовыпуск — от задания на смену</span>}</div>
              <Kpis v={view} />
            </div>
            <div className="section">
              <div className="section-head"><h2>Куда делись изделия</h2><span className="hint">от теоретического максимума к факту</span></div>
              <Losses v={view} onStops={goToOpenStops} />
            </div>
            <div className="section">
              <div className="section-head"><h2>Лента смены</h2><span className="hint">клик по остановке — разбор</span></div>
              <ShiftTimeline v={view} selected={stopId} onSelect={selectStop} />
            </div>
            <div className="section" ref={stopsRef} style={{ scrollMarginTop: 70 }}>
              <div className="section-head"><h2>Остановки</h2>
                <span className="hint">ИИ предлагает — мастер решает · <kbd>↑</kbd><kbd>↓</kbd> выбор · <kbd>Enter</kbd> подтвердить · <kbd>1</kbd>–<kbd>4</kbd> категория</span></div>
              <div className="grid-stops">
                <StopList v={view} selected={stopId} onSelect={selectStop} />
                <div ref={panelRef} className="sticky-panel">
                  <StopPanel stop={stop} categories={view.categories} user={user} saving={saving}
                    comment={comment} onComment={setComment} onDecide={decide} />
                </div>
              </div>
            </div>
          </div>
        )}
      </main>
    </>
  )
}
