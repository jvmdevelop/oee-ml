"""Замедленные циклы: серии подряд идущих циклов дольше идеального — потеря производительности."""
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.models import ShiftData

SLOW_FACTOR = 1.05  # цикл медленнее идеального более чем на 5 %
MIN_SERIES = 3  # единичные выбросы не считаем серией


@dataclass(frozen=True)
class SlowSeries:
    start: datetime
    end: datetime
    cycles: int
    avg_cycle_s: float
    ideal_cycle_s: float
    lost_pieces: float  # недоделано из-за замедления

    @property
    def minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60


def slow_series(data: ShiftData) -> list[SlowSeries]:
    ideal = data.plan.ideal_cycle_s
    per_piece = data.plan.ideal_s_per_piece
    out, cur = [], []

    def flush():
        if len(cur) >= MIN_SERIES:
            extra = sum(c.duration_s - ideal for c in cur)
            out.append(SlowSeries(
                start=cur[0].end - timedelta(seconds=cur[0].duration_s),
                end=cur[-1].end,
                cycles=len(cur),
                avg_cycle_s=sum(c.duration_s for c in cur) / len(cur),
                ideal_cycle_s=ideal,
                lost_pieces=extra / per_piece,
            ))
        cur.clear()

    for c in sorted(data.cycles, key=lambda c: c.end):
        if c.duration_s > ideal * SLOW_FACTOR:
            cur.append(c)
        else:
            flush()
    flush()
    return out
