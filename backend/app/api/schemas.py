"""DTO API. Время — ISO с локальным смещением завода."""
from datetime import datetime

from pydantic import BaseModel, Field


class Oee(BaseModel):
    availability: float
    performance: float
    quality: float
    oee: float


class Output(BaseModel):
    target_good: int
    good: int
    shortfall: int
    rejected: int
    total: int
    theoretical_max: int


class Times(BaseModel):
    planned_min: float
    run_min: float
    stop_min: float
    no_signal_min: float
    coverage: float


class Losses(BaseModel):
    """Потери в штуках."""
    availability: float
    performance: float
    quality: int


class StateOut(BaseModel):
    record_id: str
    start: datetime
    end: datetime
    state: str


class RecordOut(BaseModel):
    record_id: str
    start: datetime
    end: datetime | None = None
    text: str


class EvidenceOut(BaseModel):
    text: str
    supports: str  # категория, за которую довод


class HypothesisOut(BaseModel):
    """Противоречие станка и мастера: гипотеза кода + доводы."""
    category: str
    alternative: str
    evidence: list[EvidenceOut]


class AiOut(BaseModel):
    category: str
    confidence: float
    needs_clarification: bool
    reason: str
    explanation: str
    question: str
    source: str
    llm_pending: bool = False
    machine_label: str | None
    master_label: str | None
    hypothesis: HypothesisOut | None = None


class DecisionOut(BaseModel):
    category: str
    user: str
    time: datetime
    comment: str


class RepeatOut(BaseModel):
    """Та же причина на этом станке в других сменах."""
    category: str
    count: int
    shifts: list[str]
    total_minutes: float
    shifts_total: int


class SlowOut(BaseModel):
    """Серия замедленных циклов."""
    start: datetime
    end: datetime
    cycles: int
    avg_cycle_s: float
    ideal_cycle_s: float
    lost_pieces: float


class InsightOut(BaseModel):
    """Итог смены человеческим языком."""
    text: str
    pending: bool  # LLM уточняет формулировку


class StopOut(BaseModel):
    record_id: str
    start: datetime
    end: datetime
    minutes: float
    machine: list[RecordOut]
    master: list[RecordOut]
    ai: AiOut
    decision: DecisionOut | None
    history: list[DecisionOut]
    category: str  # итоговая: решение мастера, иначе подсказка ИИ
    confirmed: bool
    repeat: RepeatOut | None = None


class ShiftSummary(BaseModel):
    machine_id: str
    shift_id: str
    product: str
    start: datetime
    end: datetime
    oee: float
    shortfall: int
    coverage: float
    open_stops: int  # без решения мастера
    in_progress: bool = False  # смена идёт (живой поток)


class ShiftView(BaseModel):
    summary: ShiftSummary
    output: Output
    oee: Oee
    times: Times
    losses: Losses
    states: list[StateOut]
    stops: list[StopOut]
    minutes_by_category: dict[str, float]
    categories: list[str]
    insight: InsightOut
    slow: list[SlowOut] = []


class DecisionIn(BaseModel):
    category: str
    user: str = Field(default="мастер", max_length=64)
    comment: str = Field(default="", max_length=500)


class ImportResult(BaseModel):
    added: int
    shifts: list[str]


class EventIn(BaseModel):
    machine_id: str = Field(max_length=32)
    shift_id: str = Field(max_length=32)
    type: str
    ts: datetime
    ts_end: datetime | None = None
    record_id: str = Field(max_length=64)
    payload: dict = Field(default_factory=dict)


class EventsIn(BaseModel):
    source: str = Field(default="collector", max_length=16)
    events: list[EventIn] = Field(max_length=5000)


class EmulatorStart(BaseModel):
    speed: float = Field(default=300, gt=0, le=10000)


class ShiftPointOut(BaseModel):
    shift_id: str
    start: datetime
    oee: float
    good: int
    target_good: int


class MachineOut(BaseModel):
    machine_id: str
    oee: float
    lost_pieces: float
    shortfall: int
    shifts: list[ShiftPointOut]


class CauseOut(BaseModel):
    name: str
    pieces: float
    minutes: float | None
    money: float | None


class AnalyticsOut(BaseModel):
    """Все смены: станки и Парето потерь. money = None, если цены изделий не заданы (PIECE_PRICES)."""
    shifts: int
    machines: list[MachineOut]
    pareto: list[CauseOut]
    lost_pieces: float
    money: float | None
    currency: str
    missing_prices: list[str]


class Downtime1C(BaseModel):
    """Простой для 1С. id — ключ идемпотентной загрузки: повторная выгрузка обновляет запись, а не дублирует."""
    id: str
    machine_id: str
    shift_id: str
    product: str
    date: str  # дата смены, YYYY-MM-DD (местное время завода)
    start: datetime
    end: datetime
    minutes: float
    lost_pieces: float  # недовыпуск из-за простоя по идеальному циклу
    reason: str  # поломка | переналадка | ожидание сырья | иное
    reason_code: str  # BREAKDOWN | CHANGEOVER | MATERIAL | OTHER
    confirmed: bool  # False -> причина по подсказке ИИ, мастер ещё не подтвердил
    confirmed_by: str
    comment: str


class Downtime1COut(BaseModel):
    version: int = 1
    generated_at: datetime
    date_from: str
    date_to: str
    items: list[Downtime1C]
