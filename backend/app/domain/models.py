"""Доменные объекты смены. Без зависимостей от БД и API."""
from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class ShiftPlan:
    machine_id: str
    shift_id: str
    product: str
    start: datetime
    end: datetime
    planned_seconds: int  # перерыв уже вычтен
    ideal_cycle_s: float
    active_cavities: int
    target_good: int

    @property
    def ideal_s_per_piece(self) -> float:
        return self.ideal_cycle_s / self.active_cavities


@dataclass(frozen=True)
class StateInterval:
    record_id: str
    start: datetime
    end: datetime
    state: str  # RUN | STOP | BREAK | NO_SIGNAL

    @property
    def seconds(self) -> float:
        return (self.end - self.start).total_seconds()


@dataclass(frozen=True)
class Message:
    record_id: str
    time: datetime
    text: str


@dataclass(frozen=True)
class Note:
    record_id: str
    start: datetime
    end: datetime
    text: str


@dataclass(frozen=True)
class Cycle:
    cycle_no: int
    end: datetime
    duration_s: float
    produced: int


@dataclass(frozen=True)
class Quality:
    scope: str  # whole_shift | observed_cycles_only
    produced: int
    rejected: int

    @property
    def good(self) -> int:
        return self.produced - self.rejected


@dataclass(frozen=True)
class Decision:
    stop_record_id: str
    category: str
    user: str
    time: datetime
    comment: str = ""


@dataclass
class ShiftData:
    plan: ShiftPlan
    states: list[StateInterval] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    cycles: list[Cycle] = field(default_factory=list)
    quality: Quality | None = None
    decisions: list[Decision] = field(default_factory=list)  # в порядке поступления
    now: datetime | None = None  # последний момент с данными (для идущей смены)

    @property
    def in_progress(self) -> bool:
        return self.quality is None and (self.now is None or self.now < self.plan.end)

    def by_state(self, state: str) -> list[StateInterval]:
        return [s for s in self.states if s.state == state]
