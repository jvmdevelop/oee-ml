"""Выводы для мастера: повторяемость причин на станке и итог смены. Только факты, считает код."""
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from app.domain.oee import OeeResult


@dataclass(frozen=True)
class PastStop:
    shift_id: str
    record_id: str
    start: datetime
    minutes: float
    category: str
    machine_text: str = ""
    decided: bool = False  # категория подтверждена мастером


@dataclass(frozen=True)
class Repeat:
    category: str
    count: int  # включая текущую остановку
    shifts: list[str]
    total_minutes: float
    shifts_total: int  # смен этого станка в данных

    @property
    def text(self) -> str:
        times = "раза" if self.count % 10 in (2, 3, 4) and self.count % 100 not in (12, 13, 14) else "раз"
        return (f"«{self.category}» на этом станке — {self.count} {times} за {self.shifts_total} смен "
                f"({', '.join(self.shifts)}), всего {self.total_minutes:.0f} мин")


def find_repeat(category: str, history: list[PastStop], shifts_total: int) -> Repeat | None:
    """Та же причина на том же станке в других сменах. None — если случай единственный."""
    same = sorted((p for p in history if p.category == category), key=lambda p: p.start)
    if len({p.shift_id for p in same}) < 2:
        return None
    shifts = list(dict.fromkeys(p.shift_id for p in same))
    return Repeat(category, len(same), shifts, sum(p.minutes for p in same), shifts_total)


@dataclass(frozen=True)
class StopFact:
    start: datetime
    minutes: float
    category: str


@dataclass(frozen=True)
class ShiftInsight:
    facts: list[str]  # для LLM
    text: str  # шаблон: без сети показываем его


def shift_insight(r: OeeResult, stops: list[StopFact], per_piece_s: float, hhmm: Callable[[datetime], str],
                  slow: list | None = None) -> ShiftInsight:
    pcs = lambda minutes: minutes * 60 / per_piece_s  # noqa: E731 — минуты простоя -> недоделанные изделия
    facts, text = [], []

    if r.shortfall > 0:
        facts.append(f"План {r.target_good} годных, сделано {r.good}, не хватило {r.shortfall}.")
        text.append(f"Не хватило {r.shortfall} изделий до плана {r.target_good}.")
    else:
        facts.append(f"План {r.target_good} годных выполнен: сделано {r.good}.")
        text.append(f"План выполнен: {r.good} из {r.target_good}.")

    losses = sorted(
        [("остановки", r.losses.availability), ("медленные циклы", r.losses.performance), ("брак", float(r.losses.quality))],
        key=lambda x: -x[1],
    )
    facts.append("Потери в изделиях: " + ", ".join(f"{n} {v:.0f}" for n, v in losses) + ".")

    top = max(stops, key=lambda s: s.minutes, default=None)
    if top:
        facts.append(f"Самая долгая остановка: {top.category} в {hhmm(top.start)}, {top.minutes:.0f} мин ≈ {pcs(top.minutes):.0f} изделий.")

    first, value = losses[0]
    if value <= 0:
        pass
    elif first == "остановки" and top:
        text.append(f"Больше всего потеряли на остановках (−{value:.0f} шт); главная — {top.category} в {hhmm(top.start)}, "
                    f"{top.minutes:.0f} мин ≈ {pcs(top.minutes):.0f} шт.")
    else:
        text.append(f"Больше всего потеряли на {'медленных циклах' if first == 'медленные циклы' else 'браке'} (−{value:.0f} шт).")

    slow_detail = ""
    if slow:  # откуда потеря скорости: серии замедленных циклов
        longest = max(slow, key=lambda x: x.cycles)
        slow_detail = (f" ({len(slow)} {'серия' if len(slow) == 1 else 'серии' if len(slow) < 5 else 'серий'} "
                       f"с циклом {longest.avg_cycle_s:.0f} с вместо {longest.ideal_cycle_s:.0f})")
        facts.append(f"Медленные циклы: {len(slow)} серий, цикл {longest.avg_cycle_s:.0f} с вместо {longest.ideal_cycle_s:.0f}, "
                     f"самая долгая {hhmm(longest.start)}–{hhmm(longest.end)}.")
    if first == "медленные циклы" and slow_detail and text:
        text[-1] = text[-1].replace(" шт).", f" шт: {slow_detail.strip()[1:-1]}).")
    rest = [(n, v) for n, v in losses[1:] if v >= 0.05 * max(r.theoretical_max, 1)]
    if rest:
        text.append("Ещё: " + ", ".join(f"{n} −{v:.0f} шт{slow_detail if n == 'медленные циклы' else ''}" for n, v in rest) + ".")

    if r.no_signal_s > 0:  # без связи: потери не видны, недовыпуск частично из-за пропуска данных
        gap = f"Нет данных со станка {r.no_signal_s / 60:.0f} мин (≈ {pcs(r.no_signal_s / 60):.0f} изделий не учтены) — проверьте связь."
        facts.append(gap)
        text.append(gap)
    return ShiftInsight(facts, " ".join(text))
