// Типы и вызовы API бэкенда (см. backend/app/api/schemas.py)

export interface ShiftSummary {
  machine_id: string
  shift_id: string
  product: string
  start: string
  end: string
  oee: number
  shortfall: number
  coverage: number
  open_stops: number
  in_progress: boolean
}

export interface RecordOut { record_id: string; start: string; end: string | null; text: string }
export interface DecisionOut { category: string; user: string; time: string; comment: string }

export interface AiOut {
  category: string
  confidence: number
  needs_clarification: boolean
  reason: string
  explanation: string
  question: string
  source: string
  llm_pending: boolean
  machine_label: string | null
  master_label: string | null
}

export interface StopOut {
  record_id: string
  start: string
  end: string
  minutes: number
  machine: RecordOut[]
  master: RecordOut[]
  ai: AiOut
  decision: DecisionOut | null
  history: DecisionOut[]
  category: string
  confirmed: boolean
  repeat: { category: string; count: number; shifts: string[]; total_minutes: number; shifts_total: number } | null
}

export interface StateOut { record_id: string; start: string; end: string; state: string }

export interface ShiftView {
  summary: ShiftSummary
  output: { target_good: number; good: number; shortfall: number; rejected: number; total: number; theoretical_max: number }
  oee: { availability: number; performance: number; quality: number; oee: number }
  times: { planned_min: number; run_min: number; stop_min: number; no_signal_min: number; coverage: number }
  losses: { availability: number; performance: number; quality: number }
  states: StateOut[]
  stops: StopOut[]
  minutes_by_category: Record<string, number>
  categories: string[]
  insight: { text: string; pending: boolean }
  slow: { start: string; end: string; cycles: number; avg_cycle_s: number; ideal_cycle_s: number; lost_pieces: number }[]
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init)
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? r.statusText)
  return r.json()
}

export const api = {
  health: () => req<{ ok: boolean; llm: boolean; model: string; demo: boolean }>('/api/health'),
  demoReset: () => req<{ ok: boolean }>('/api/demo/reset', { method: 'POST' }),
  shifts: () => req<ShiftSummary[]>('/api/shifts'),
  shift: (m: string, s: string) => req<ShiftView>(`/api/shifts/${m}/${s}`),
  decide: (m: string, s: string, stop: string, body: { category: string; user: string; comment: string }) =>
    req<ShiftView>(`/api/shifts/${m}/${s}/stops/${stop}/decision`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  emulatorStart: (speed: number) =>
    req<{ machine_id: string; shift_id: string; events: number }>('/api/emulator/start', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ speed }),
    }),
  exportUrl: (m: string, s: string) => `/api/shifts/${m}/${s}/export.csv`,
  importCsv: (files: File[]) => {
    const fd = new FormData()
    files.forEach((f) => fd.append('files', f))
    return req<{ added: number; shifts: string[] }>('/api/import', { method: 'POST', body: fd })
  },
}

// время приходит в локальном часовом поясе завода: берём HH:MM как есть
export const hhmm = (iso: string) => iso.slice(11, 16)
export const pct = (x: number, d = 1) => `${(x * 100).toFixed(d).replace('.', ',')} %`
export const num = (x: number) => Math.round(x).toLocaleString('ru-RU')

export const CATEGORY_COLOR: Record<string, string> = {
  'поломка': '#cf1322',
  'переналадка': '#1677ff',
  'ожидание сырья': '#d48806',
  'иное': '#8c8c8c',
  'не определено': '#d9d9d9',
}

// что предложить мастеру основной кнопкой: при противоречии / без причины — ничего (выбор за мастером)
export function primaryChoice(stop: StopOut): string | null {
  if (stop.ai.reason === 'conflict' || stop.ai.reason === 'no_info') return null
  return stop.ai.category
}

// варианты при противоречии: что говорит станок и что мастер
export function conflictChoices(stop: StopOut): { label: string; category: string }[] {
  if (stop.ai.reason !== 'conflict') return []
  const out = []
  if (stop.ai.machine_label) out.push({ label: 'По станку', category: stop.ai.machine_label })
  if (stop.ai.master_label && stop.ai.master_label !== stop.ai.machine_label) out.push({ label: 'По мастеру', category: stop.ai.master_label })
  return out
}
