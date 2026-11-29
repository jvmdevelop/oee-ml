import { DownloadOutlined, PlayCircleOutlined, UploadOutlined } from '@ant-design/icons'
import { Alert, App as AntApp, Button, Col, Input, Layout, Row, Select, Space, Spin, Tag, Typography, Upload } from 'antd'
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

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Layout.Header style={{ background: '#001529', display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap', height: 'auto', padding: '8px 16px' }}>
        <Typography.Title level={4} style={{ color: '#fff', margin: 0 }}>Разбор смены ТПА</Typography.Title>
        <Select style={{ minWidth: 280 }} value={current} onChange={setCurrent}
          options={shifts.map((s) => ({
            value: key(s),
            label: <span>{s.in_progress && <Tag color="green">LIVE</Tag>}{s.machine_id} · {s.shift_id} · {s.product} · {s.start.slice(0, 10)} · OEE {pct(s.oee, 0)} {s.open_stops > 0 && <Tag color="orange">{s.open_stops}</Tag>}</span>,
          }))} />
        <Space style={{ marginLeft: 'auto' }} wrap>
          {llm !== undefined && <Tag color={llm ? 'green' : 'default'}>{llm ? 'LLM подключена' : 'ИИ офлайн (классификатор)'}</Tag>}
          <Input style={{ width: 160 }} value={user} prefix="👤"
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
            <Button icon={<UploadOutlined />}>Загрузить CSV</Button>
          </Upload>
          <Button icon={<PlayCircleOutlined />} onClick={startEmulator}>Эмулятор ТПА</Button>
          {view && <Button icon={<DownloadOutlined />} href={api.exportUrl(view.summary.machine_id, view.summary.shift_id)}>Выгрузка для 1С</Button>}
        </Space>
      </Layout.Header>

      <Layout.Content style={{ padding: 16, maxWidth: 1400, width: '100%', margin: '0 auto' }}>
        {error && <Alert type="error" message="Нет связи с сервером" description={error} showIcon closable style={{ marginBottom: 12 }} />}
        {!view ? <Spin size="large" style={{ display: 'block', marginTop: 80 }} /> : (
          <Space direction="vertical" size={12} style={{ width: '100%' }}>
            {view.summary.in_progress && (
              <Alert type="success" showIcon message="Смена идёт — данные поступают со станка в реальном времени"
                description="OEE и потери — за прошедшее плановое время; недовыпуск — от задания на всю смену." />
            )}
            {view.summary.open_stops > 0 && (
              <Alert type="warning" showIcon message={`Остановок без решения мастера: ${view.summary.open_stops}`} />
            )}
            {view.times.coverage < 1 && (
              <Alert type="info" showIcon message={`Данные неполные: покрытие ${pct(view.times.coverage)} · нет связи ${Math.round(view.times.no_signal_min)} мин`}
                description="Время без связи не считается простоем; недовыпуск частично объясняется пропуском данных." />
            )}
            <Kpis v={view} />
            <Losses v={view} />
            <ShiftTimeline v={view} selected={stopId} onSelect={setStopId} />
            <Row gutter={[12, 12]}>
              <Col xs={24} lg={9}><StopList v={view} selected={stopId} onSelect={setStopId} /></Col>
              <Col xs={24} lg={15}>
                <StopPanel key={stopId} stop={stop} categories={view.categories} user={user} saving={saving} onDecide={decide} />
              </Col>
            </Row>
          </Space>
        )}
      </Layout.Content>
    </Layout>
  )
}
