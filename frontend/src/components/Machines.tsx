import { Empty, Spin, Tooltip } from 'antd'
import { useEffect, useState } from 'react'
import { type Analytics, api, num, pct } from '../api'

const money = (x: number, cur: string) => `${Math.round(x).toLocaleString('ru-RU')} ${cur}`

// тренд OEE по сменам: линия 2px, точки с подсказкой
function Trend({ points }: { points: Analytics['machines'][number]['shifts'] }) {
  const w = 220, h = 44, pad = 6
  if (points.length === 0) return null
  const lo = Math.min(...points.map((p) => p.oee)) - 0.02, hi = Math.max(...points.map((p) => p.oee)) + 0.02
  const x = (i: number) => pad + (points.length === 1 ? (w - 2 * pad) / 2 : (i * (w - 2 * pad)) / (points.length - 1))
  const y = (v: number) => h - pad - ((v - lo) / (hi - lo || 1)) * (h - 2 * pad)
  return (
    <svg width={w} height={h} role="img" aria-label={`OEE по сменам: ${points.map((p) => `${p.shift_id} ${pct(p.oee, 0)}`).join(', ')}`}>
      <polyline fill="none" stroke="#171717" strokeWidth={2} strokeLinejoin="round"
        points={points.map((p, i) => `${x(i)},${y(p.oee)}`).join(' ')} />
      {points.map((p, i) => (
        <Tooltip key={p.shift_id} title={`${p.shift_id} · ${p.start.slice(0, 10)} · OEE ${pct(p.oee)} · годных ${num(p.good)} из ${num(p.target_good)}`}>
          <g style={{ cursor: 'default' }}>
            <circle cx={x(i)} cy={y(p.oee)} r={12} fill="transparent" />
            <circle cx={x(i)} cy={y(p.oee)} r={4} fill="#171717" stroke="#fff" strokeWidth={2} />
          </g>
        </Tooltip>
      ))}
    </svg>
  )
}

// Экран «Станки»: сводка по всем завершённым сменам. Считает бэкенд: GET /api/analytics, backend/app/domain/analytics.py.
// Для каждой смены берётся тот же расчёт, что на экране смены (oee.py по событиям events), затем суммируется:
//   потеряно, шт   = Σ по сменам: остановки (минуты STOP × 60 / время на изделие) + медленные циклы + брак
//   OEE станка     = Σ годные × время на изделие / Σ (плановое время − NO_SIGNAL) — взвешено по времени, не среднее процентов
//   недовыпуск     = Σ max(план − годные, 0)
//   Парето         = потери в штуках по категориям: остановки — по DECISION мастера, без решения — по подсказке ИИ
//   деньги         = штуки × цена изделия из PIECE_PRICES; нет цены хоть у одного изделия → деньги не показываем
export function Machines({ onOpen }: { onOpen: (machine: string, shift: string) => void }) {
  const [a, setA] = useState<Analytics>()
  const [error, setError] = useState<string>()
  useEffect(() => { api.analytics().then(setA).catch((e) => setError(String(e))) }, [])

  if (error) return <div className="notice" style={{ margin: 24 }}>{error}</div>
  if (!a) return <Spin size="large" style={{ display: 'block', marginTop: 80 }} />
  if (a.shifts === 0) return <Empty style={{ marginTop: 80 }} description="Нет завершённых смен" />
  const max = Math.max(...a.pareto.map((c) => c.pieces), 1)

  return (
    <main className="machines">
      <div className="work-head"><h1>Станки</h1><span className="pill muted">{a.shifts} смен · все станки</span></div>

      <div className="box hero">
        <div className="box-title">Потеряно за {a.shifts} смен</div>
        <div className="hero-num num">{num(a.lost_pieces)} шт{a.money != null && <span className="hero-money"> ≈ {money(a.money, a.currency)}</span>}</div>
        <div className="kpi-sub">
          {a.money != null
            ? 'Деньги — по ценам изделий из настроек (PIECE_PRICES).'
            : <>Деньги не считаем: не задана цена {a.missing_prices.map((p) => `«${p}»`).join(', ')}. Задайте <code>PIECE_PRICES</code>, например <code>Корпус=120;Крышка=45</code>.</>}
          {' '}Потери — от теоретического максимума: остановки, медленные циклы, брак.
        </div>
      </div>

      <div className="box" style={{ marginTop: 12 }}>
        <div style={{ fontWeight: 600 }}>OEE по станкам</div>
        <table className="mtable">
          <thead><tr><th>Станок</th><th>OEE</th><th>По сменам</th><th>Недовыпуск</th><th>Потери</th></tr></thead>
          <tbody>
            {a.machines.map((m) => (
              <tr key={m.machine_id}>
                <td><b>{m.machine_id}</b></td>
                <td className="num">{pct(m.oee)}</td>
                <td><Trend points={m.shifts} />
                  <div className="kpi-sub" style={{ marginTop: 0 }}>
                    {m.shifts.map((p, i) => (
                      <span key={p.shift_id}>{i > 0 && ' · '}<a onClick={() => onOpen(m.machine_id, p.shift_id)}>{p.shift_id}</a> {pct(p.oee, 0)}</span>
                    ))}
                  </div>
                </td>
                <td className="num">{num(m.shortfall)} шт</td>
                <td className="num">{num(m.lost_pieces)} шт</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="box" style={{ marginTop: 12 }}>
        <div style={{ fontWeight: 600 }}>Куда уходят изделия — по причинам</div>
        <div className="kpi-sub">Остановки — по решению мастера, а где его нет — по подсказке ИИ.</div>
        <div style={{ marginTop: 12 }}>
          {a.pareto.map((c) => (
            <Tooltip key={c.name} placement="topLeft"
              title={`${c.name}: ${num(c.pieces)} шт${c.minutes != null ? ` · ${num(c.minutes)} мин простоя` : ''}${c.money != null ? ` · ${money(c.money, a.currency)}` : ''}`}>
              <div className="pareto-row">
                <span>{c.name}</span>
                <div className="pareto-track"><div style={{ width: `${(c.pieces / max) * 100}%` }} /></div>
                <span className="num">{num(c.pieces)} шт{c.money != null && <span className="kpi-sub"> · {money(c.money, a.currency)}</span>}</span>
              </div>
            </Tooltip>
          ))}
        </div>
      </div>
    </main>
  )
}
