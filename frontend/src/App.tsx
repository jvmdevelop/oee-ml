import { DownloadOutlined, PlayCircleFilled, UploadOutlined, UserOutlined } from '@ant-design/icons'
import { App as AntApp, Button, Input, Select, Spin, Upload } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { type ShiftSummary, type ShiftView, api, pct } from './api'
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
    setView(undefined)
    api.shift(m, s).then((v) => {
      setView(v)
      setStopId(v.stops[0]?.record_id)
    }).catch((e) => setError(String(e)))
  }, [current])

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

  const decide = async (category: string, comment: string) => {
    if (!view || !stopId) return
    setSaving(true)
    try {
      const v = await api.decide(view.summary.machine_id, view.summary.shift_id, stopId, { category, user, comment })
      setView(v)
      message.success(`Сохранено: ${category}`)
      setShifts((list) => list.map((x) => (key(x) === key(v.summary) ? v.summary : x)))
      const next = v.stops.find((s) => !s.confirmed)  // сразу к следующей нерешённой
      if (next) setStopId(next.record_id)
    } catch (e) {
      message.error(String(e))
    } finally {
      setSaving(false)
    }
  }

  const stop = view?.stops.find((s) => s.record_id === stopId)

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
            <span className="pill"><span className="dot" style={{ background: view.summary.open_stops ? '#d48806' : '#22c55e' }} />
              {view.summary.open_stops ? `Без решения мастера: ${view.summary.open_stops}` : 'Все остановки разобраны'}</span>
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
          <>
            <div className="section" style={{ marginTop: 8 }}>
              <div className="section-head"><h2>Итоги смены</h2>
                {view.summary.in_progress && <span className="hint">OEE — за прошедшее время; недовыпуск — от задания на смену</span>}</div>
              <Kpis v={view} />
            </div>
            <div className="section">
              <div className="section-head"><h2>Куда делись изделия</h2><span className="hint">от теоретического максимума к факту</span></div>
              <Losses v={view} />
            </div>
            <div className="section">
              <div className="section-head"><h2>Лента смены</h2><span className="hint">клик по остановке — разбор</span></div>
              <ShiftTimeline v={view} selected={stopId} onSelect={setStopId} />
            </div>
            <div className="section">
              <div className="section-head"><h2>Остановки</h2><span className="hint">ИИ предлагает — мастер решает</span></div>
              <div className="grid-stops">
                <StopList v={view} selected={stopId} onSelect={setStopId} />
                <StopPanel key={stopId} stop={stop} categories={view.categories} user={user} saving={saving} onDecide={decide} />
              </div>
            </div>
          </>
        )}
      </main>
    </>
  )
}
