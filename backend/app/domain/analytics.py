"""Аналитика по всем сменам: OEE станков, Парето потерь в изделиях, деньги — только по введённым ценам.

Детерминированно, ИИ не участвует. Цена изделия в данных кейса нет -> задаётся переменной PIECE_PRICES.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from app.domain.oee import OeeResult

SLOW = "медленные циклы"
SCRAP = "брак"


@dataclass(frozen=True)
class ShiftFacts:
    machine_id: str
    shift_id: str
    product: str
    start: datetime
    oee: OeeResult
    per_piece_s: float
    stop_minutes: dict[str, float]  # категория -> минуты (решение мастера или подсказка ИИ)


@dataclass(frozen=True)
class ShiftPoint:
    shift_id: str
    start: datetime
    oee: float
    good: int
    target_good: int


@dataclass
class MachineStats:
    machine_id: str
    shifts: list[ShiftPoint] = field(default_factory=list)
    oee: float = 0.0  # по всем сменам: Σ годные × цикл / Σ время с данными
    lost_pieces: float = 0.0
    shortfall: int = 0


@dataclass(frozen=True)
class Cause:
    name: str
    pieces: float
    minutes: float | None  # для остановок
    money: float | None


@dataclass(frozen=True)
class Analytics:
    shifts: int
    machines: list[MachineStats]
    pareto: list[Cause]  # по убыванию
    lost_pieces: float
    money: float | None
    currency: str
    missing_prices: list[str]  # изделия без цены -> деньги не считаем


def parse_prices(raw: str) -> dict[str, float]:
    """«Корпус=120; Крышка=45» -> {"корпус": 120.0, ...}. Ошибки формата пропускаем."""
    out = {}
    for part in raw.split(";"):
        name, _, value = part.partition("=")
        try:
            if name.strip():
                out[name.strip().lower()] = float(value.replace(",", ".").replace(" ", ""))
        except ValueError:
            continue
    return out


def build(facts: list[ShiftFacts], prices: dict[str, float], currency: str = "₸") -> Analytics:
    pieces: dict[str, float] = defaultdict(float)
    minutes: dict[str, float] = defaultdict(float)
    money: dict[str, float] = defaultdict(float)
    machines: dict[str, MachineStats] = {}
    good_s: dict[str, float] = defaultdict(float)
    covered_s: dict[str, float] = defaultdict(float)
    missing = sorted({f.product for f in facts if f.product.lower() not in prices})

    for f in sorted(facts, key=lambda x: x.start):
        r, price = f.oee, prices.get(f.product.lower(), 0.0)
        lost = {cat: m * 60 / f.per_piece_s for cat, m in f.stop_minutes.items() if m > 0}
        lost[SLOW] = max(r.losses.performance, 0.0)
        lost[SCRAP] = float(r.losses.quality)
        for cat, n in lost.items():
            pieces[cat] += n
            money[cat] += n * price
        for cat, m in f.stop_minutes.items():
            minutes[cat] += m

        ms = machines.setdefault(f.machine_id, MachineStats(f.machine_id))
        ms.shifts.append(ShiftPoint(f.shift_id, f.start, r.oee, r.good, r.target_good))
        ms.lost_pieces += sum(lost.values())
        ms.shortfall += r.shortfall
        good_s[f.machine_id] += r.good * f.per_piece_s
        covered_s[f.machine_id] += r.planned_s - r.no_signal_s

    for m, ms in machines.items():
        ms.oee = good_s[m] / covered_s[m] if covered_s[m] else 0.0

    with_money = not missing and bool(facts)
    pareto = sorted(
        (Cause(c, n, minutes.get(c), money[c] if with_money else None) for c, n in pieces.items() if n > 0),
        key=lambda c: -c.pieces,
    )
    return Analytics(
        shifts=len(facts),
        machines=sorted(machines.values(), key=lambda m: m.machine_id),
        pareto=pareto,
        lost_pieces=sum(c.pieces for c in pareto),
        money=sum(money.values()) if with_money else None,
        currency=currency,
        missing_prices=missing,
    )
