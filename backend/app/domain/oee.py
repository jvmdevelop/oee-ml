"""Расчёт OEE смены. Детерминированно; ИИ не участвует."""
from dataclasses import dataclass

from app.domain.models import ShiftData


@dataclass(frozen=True)
class Losses:
    """Потери в штуках: почему не дошли от теоретического максимума до факта."""

    availability: float  # стояли
    performance: float  # медленные циклы / микропаузы
    quality: int  # брак


@dataclass(frozen=True)
class OeeResult:
    planned_s: float
    run_s: float
    stop_s: float
    no_signal_s: float
    coverage: float  # доля планового времени с данными
    total: int
    good: int
    rejected: int
    availability: float
    performance: float
    quality: float
    oee: float
    target_good: int
    shortfall: int
    theoretical_max: int
    losses: Losses


def compute(data: ShiftData) -> OeeResult:
    plan = data.plan
    per_piece = plan.ideal_s_per_piece

    planned_s = float(plan.planned_seconds)
    if data.in_progress and data.now:  # идущая смена: плановое время — только прошедшее
        elapsed = (data.now - plan.start).total_seconds() - sum(s.seconds for s in data.by_state("BREAK"))
        planned_s = min(planned_s, max(elapsed, 0.0))
    run_s = sum(s.seconds for s in data.by_state("RUN"))
    stop_s = sum(s.seconds for s in data.by_state("STOP"))
    no_signal_s = sum(s.seconds for s in data.by_state("NO_SIGNAL"))
    covered_s = planned_s - no_signal_s  # нет связи -> не штрафуем доступность, показываем покрытие

    if data.quality:
        total, rejected = data.quality.produced, data.quality.rejected
    else:  # нет сводки ОТК: выпуск по циклам, брак неизвестен
        total, rejected = sum(c.produced for c in data.cycles), 0
    good = total - rejected

    availability = run_s / covered_s if covered_s else 0.0
    performance = total * per_piece / run_s if run_s else 0.0
    quality = good / total if total else 0.0

    return OeeResult(
        planned_s=planned_s,
        run_s=run_s,
        stop_s=stop_s,
        no_signal_s=no_signal_s,
        coverage=covered_s / planned_s if planned_s else 1.0,
        total=total,
        good=good,
        rejected=rejected,
        availability=availability,
        performance=performance,
        quality=quality,
        oee=availability * performance * quality,
        target_good=plan.target_good,
        shortfall=max(plan.target_good - good, 0),
        theoretical_max=round(planned_s / per_piece),
        losses=Losses(
            availability=(covered_s - run_s) / per_piece,
            performance=(run_s - total * per_piece) / per_piece,
            quality=rejected,
        ),
    )
