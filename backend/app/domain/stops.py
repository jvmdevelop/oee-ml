"""Остановки: сопоставление STOP + сообщение станка + заметка мастера; минуты по причинам."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from app.domain.models import Decision, Message, Note, ShiftData, StateInterval

CATEGORIES = ("поломка", "переналадка", "ожидание сырья", "иное")
# коды причин для обмена с 1С: стабильны, не зависят от текста категории
CATEGORY_CODES = {"поломка": "BREAKDOWN", "переналадка": "CHANGEOVER", "ожидание сырья": "MATERIAL", "иное": "OTHER"}
UNKNOWN = "не определено"


@dataclass(frozen=True)
class MatchedNote:
    note: Note
    overlap_s: float  # пересечение с остановкой


@dataclass
class Stop:
    interval: StateInterval
    messages: list[Message] = field(default_factory=list)
    notes: list[MatchedNote] = field(default_factory=list)
    decision: Decision | None = None  # последнее решение мастера
    history: list[Decision] = field(default_factory=list)

    @property
    def record_id(self) -> str:
        return self.interval.record_id

    @property
    def minutes(self) -> float:
        return self.interval.seconds / 60  # только по границам STOP

    @property
    def machine_text(self) -> str:
        return " ".join(m.text for m in self.messages)

    @property
    def master_text(self) -> str:
        return " ".join(n.note.text for n in self.notes)


def _overlap(a0: datetime, a1: datetime, b0: datetime, b1: datetime) -> float:
    return max((min(a1, b1) - max(a0, b0)).total_seconds(), 0.0)


def match_stops(data: ShiftData) -> list[Stop]:
    """Интервалы [start, end). Сообщение — внутри остановки; заметка — любое перекрытие."""
    stops = []
    for iv in data.by_state("STOP"):
        stop = Stop(iv)
        stop.messages = [m for m in data.messages if iv.start <= m.time < iv.end]
        stop.notes = sorted(
            (MatchedNote(n, ov) for n in data.notes if (ov := _overlap(iv.start, iv.end, n.start, n.end)) > 0),
            key=lambda mn: -mn.overlap_s,
        )
        stop.history = [d for d in data.decisions if d.stop_record_id == iv.record_id]
        stop.decision = stop.history[-1] if stop.history else None
        stops.append(stop)
    return stops


def minutes_by_category(stops: list[Stop], category_of: dict[str, str]) -> dict[str, float]:
    """category_of: record_id остановки -> категория (решение мастера или подсказка ИИ)."""
    out: dict[str, float] = defaultdict(float, {c: 0.0 for c in CATEGORIES})
    for s in stops:
        out[category_of.get(s.record_id, UNKNOWN)] += s.minutes
    return dict(out)
