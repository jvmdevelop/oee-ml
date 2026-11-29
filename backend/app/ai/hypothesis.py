"""Гипотеза первопричины при противоречии станка и мастера. Доводы считает код; LLM их только пересказывает.

Довод = факт + за какую категорию он говорит + вес. Гипотеза — категория с большим весом (ничья -> мастер).
"""
import re
from collections import Counter
from dataclasses import dataclass

COVERAGE_MIN = 0.5  # заметка должна покрывать хотя бы половину остановки
# мастер прямо отрицает связь с сигналом станка
_DENIAL = re.compile(r"[^.!?]*(не подтвержд|не связан|не из-за|ложн|без аварии)[^.!?]*[.!?]?", re.I)


@dataclass(frozen=True)
class Evidence:
    text: str
    supports: str  # категория, за которую говорит довод
    weight: int = 1


@dataclass(frozen=True)
class Hypothesis:
    category: str
    alternative: str
    evidence: tuple[Evidence, ...]

    @property
    def text(self) -> str:
        """Для LLM: гипотеза и доводы одной строкой."""
        ev = "; ".join(f"{e.text} (за «{e.supports}»)" for e in self.evidence)
        return f"Противоречие станка и мастера. Гипотеза кода: «{self.category}», альтернатива «{self.alternative}». Доводы: {ev}"


def _norm(t: str) -> str:
    return " ".join(t.lower().split())


def build(machine_label: str, master_label: str, machine_text: str, master_text: str,
          coverage: float, past: list[tuple[str, str]] = ()) -> Hypothesis:
    """past: (сообщение станка, подтверждённая категория) прошлых остановок этого станка."""
    ev = [Evidence("Заметка мастера описывает, что делали во время остановки; сообщение станка — сигнал, а не причина",
                   master_label)]
    if m := _DENIAL.search(master_text):
        ev.append(Evidence(f"Мастер прямо пишет: «{m.group(0).strip()}»", master_label, 2))
    pct = round(min(coverage, 1.0) * 100)
    if coverage >= COVERAGE_MIN:
        ev.append(Evidence(f"Заметка покрывает {pct} % остановки", master_label))
    else:
        ev.append(Evidence(f"Заметка покрывает только {pct} % остановки — может быть о другом событии", machine_label))
    seen = Counter(cat for text, cat in past if _norm(text) == _norm(machine_text) and cat in (machine_label, master_label))
    for cat, n in seen.most_common():
        ev.append(Evidence(f"Раньше при «{machine_text}» мастер подтверждал «{cat}» — {n} раз(а)", cat, n))

    score = Counter()
    for e in ev:
        score[e.supports] += e.weight
    cat = master_label if score[master_label] >= score[machine_label] else machine_label
    return Hypothesis(cat, machine_label if cat == master_label else master_label, tuple(ev))
